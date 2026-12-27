"""
The AI that helps a student start a plan, choose classes and change things.

The AI only reads and sorts. Every class it suggests comes from
find_electives, and every change goes through changes.py, so the plan
always follows the rules.
"""
import re
from pathlib import Path
from typing import Literal, TypedDict

from langgraph.graph import StateGraph, START, END
from langgraph.graph.state import CompiledStateGraph
from pydantic import BaseModel

from agent import INDEX, LLM, TakenCourse
from changes import LATER, join_names, make_change, put_class
from full_plan import CATALOG, find_electives, get_subject, solve
from graduation import counts_for, get_units
from history import label_all
from planner import find_term
from rules import prereqs_to_text
from search import search_courses
from sequences import SEQUENCES
from specializations import SPECIALIZATIONS, get_group

PROMPTS = Path(__file__).parent / "prompts"
READ_PROMPT = (PROMPTS / "read_prompt.md").read_text()
WISH_PROMPT = (PROMPTS / "wish_prompt.md").read_text()
PICK_PROMPT = (PROMPTS / "pick_prompt.md").read_text()
PLAN_PROMPT = (PROMPTS / "plan_prompt.md").read_text()
COURSE_PROMPT = (PROMPTS / "course_prompt.md").read_text()
VOICE = (PROMPTS / "voice.md").read_text()
UNSURE = "I don't know."
# there are no facts about these, and the AI makes them up
OPINIONS = (r"\b(hard(er|est)?|eas(y|ier|iest)|difficult|bird|fun|boring|worth|best|worst|better|profs?|"
            r"professors?|average|workload|useful|jobs?|salary)\b")
HELLO = r"^\W*(hi+|hey+|hello|yo|honk|thanks?|thank you|thx|ty)( goose| so much| a lot)?\W*$"
# the official pages saved for search, by course
SAVED = {page.metadata["course"]: page.text for page in INDEX.docstore.docs.values()}
MAX_PICKS = 3
MAX_ADD = 40
IDEAS = "Nothing matches that exactly, but any of these would fit."
SEASONS = {"W": "Winter", "S": "Spring", "F": "Fall"}
MAX_NAMED = 4  # name the classes it added, up to this many
AREAS = {
    "communication": ("comm1", "comm2"),
    "cs": ("cs1", "cs2", "cs3"),
    "arts": ("arts2", "arts", "deep", "either"),
    "science": ("science2", "science", "deep", "either"),
}


# the AI makes up areas and miscounts, so these words must be in the message
AREA_WORDS = {"arts": r"\barts?\b", "science": r"\bscien", "cs": r"\bcs\b|computer",
              "communication": r"\bcomm", "specialization": r"\bspec"}
ALL_WORDS = r"\b(all|every|everything|rest)\b"
PLACES = {"first": 0, "second": 1, "third": 2, "last": -1}
CODE = r"\b([A-Za-z]{2,8}) ?(\d{3}[A-Za-z]?)\b"
SUBJECTS = {get_subject(course) for course in CATALOG}
TERM = r"\b(winter|spring|summer|fall|autumn)( term)?( of)? (20\d\d)\b"
LEVEL = r"\b((winter|spring|summer|fall|autumn) )?([1-4][ab])\b( term)?"
NEAR = r"\b(last|next) (fall|autumn|winter|spring|summer)\b(?! \d)"
SAME = {"Summer": "Spring", "Autumn": "Fall"}
WHEN_WORDS = r"\b(winter|spring|summer|fall|autumn|next|last)\b"
SWAP_WORDS = r"\b(swap|switch|replace|instead of|trade)\b"
ADD_WORDS = r"\b(add|put)\b"
TOOK_WORDS = r"\b(took|finished|passed|completed)\b"
NOT_TAKEN = (r"\b(didn'?t|did not|haven'?t|have not|never) "
             r"(take|taken|took|finish|finished|do|done|pass|passed)\b")
LIKE_WORDS = r"\b(like|similar)\b"  # "something like CS341" is not CS341


# Pydantic stuff
class Student(BaseModel):
    year: int | None
    taken: list[TakenCourse]
    spec: str | None
    coop: bool | None
    sequence: int | None


class Change(BaseModel):
    do: Literal["add", "remove", "move", "study", "coop", "off", "spec", "year",
                "sequence", "advanced", "normal", "grade"]
    course: str | None
    term: str | None
    value: str | None


class Wish(BaseModel):
    kind: Literal["change", "pick", "course", "plan", "other"]
    changes: list[Change]
    words: list[str]
    area: Literal["arts", "science", "cs", "communication", "specialization"] | None
    term: str | None
    add: bool
    count: int


class Picks(BaseModel):
    courses: list[str]


# LangGraph stuff
class HelpState(TypedDict):
    question: str
    history: list[str]
    settings: dict
    plan: dict
    part: str
    term: str
    kind: str
    changes: list[dict]
    words: list[str]
    area: str
    add: bool
    count: int
    found: list[dict]
    near: bool
    picks: list[dict]
    answer: str
    show: str


def read_student(question: str) -> dict:
    """
    Pull the first answers out of a student's own words.

    Args:
        question: What the student typed, like "I graduate in 2030 and I
            took CS135 with 85".

    Returns:
        year, taken, spec, coop and sequence. A thing they didn't say is
        None.
        spec is a key of SPECIALIZATIONS, or "" for none.
    """
    prompt = READ_PROMPT.format(specs=", ".join(SPECIALIZATIONS), question=question)
    info = Student.model_validate(LLM.with_structured_output(Student).invoke(prompt))
    spec = info.spec if info.spec in SPECIALIZATIONS else "" if info.spec == "none" else None
    return {"year": info.year, "taken": [t.model_dump() for t in info.taken],
            "spec": spec, "coop": True if info.sequence else info.coop,
            "sequence": str(info.sequence) if str(info.sequence) in SEQUENCES else ""}


def list_open(plan: dict, area: str) -> list[str]:
    """
    List the kinds of spots that still need a class.

    Args:
        plan: The finished state from solve.
        area: A key of AREAS, or "specialization". Empty means every kind.

    Returns:
        Spot ids, like ["ai:3", "comm1", "arts"].
    """
    groups = plan["special"]["groups"] if plan["special"] else []
    special = [g["id"] for g in groups if g["open"]]
    left = [part for part, n in plan["degree"]["left"].items() if n]
    if area == "specialization":
        return special
    if area:
        return [part for part in AREAS[area] if part in left]
    return special + left


def find_idea(question: str, history: list[str]) -> str:
    """
    Find the class they mean by "the second one".

    Args:
        question: What the student typed.
        history: The last messages. The goose's ideas look like
            "Goose: How about these? Ideas: MUSIC116 PHIL145".

    Returns:
        A course code, or "" if they don't mean one of the ideas.
    """
    place = re.search(rf"\b({'|'.join(PLACES)}) (one|class|course)\b", question.lower())
    lists = [line.split("Ideas:")[1].split() for line in history if "Ideas:" in line]
    ideas = lists[-1] if place and lists else []
    spot = PLACES[place.group(1)] if ideas else 0
    return ideas[spot] if spot < len(ideas) else ""


def name_terms(question: str, settings: dict, plan: dict) -> str:
    """
    Swap names like "fall 1A" for the real term, so nothing has to guess.

    Args:
        question: What the student typed, like "add AFM101 to my 1a".
        settings: Planner settings from read_settings.
        plan: The finished state from solve.

    Returns:
        The same message with full term names, like "add AFM101 to my
        Fall 2026".
    """
    labels = label_all(settings["past"], plan["terms"], settings["level"])
    names = {label: name for name, label in labels.items()}

    def full(found: re.Match) -> str:
        season = found.group(1).title()
        return f"{SAME.get(season, season)} {found.group(4)}"

    def near(found: re.Match) -> str:
        season = found.group(2).title()
        season = SAME.get(season, season)
        last = found.group(1).lower() == "last"
        terms = list(settings["past"])[::-1] if last else [t["name"] for t in plan["terms"]]
        return next((name for name in terms if name.startswith(season)), found.group())

    question = re.sub(NEAR, near, question, flags=re.I)
    question = re.sub(LEVEL, lambda m: names.get(m.group(3).upper(), m.group()), question, flags=re.I)
    return re.sub(TERM, full, question, flags=re.I)


def fix_changes(wish: Wish, question: str, term: str) -> tuple[str, list[dict]]:
    """
    Make the changes match the classes and terms the student typed.

    The small AI swaps in other classes and terms, so their words win.

    Args:
        wish: What the AI read from the message.
        question: The message, from name_terms.
        term: The term they tapped, or "".

    Returns:
        The kind of wish, and its changes.
    """
    words = question.lower()
    codes = [(subject.upper(), number.upper()) for subject, number in re.findall(CODE, question)]
    named = list(dict.fromkeys(a + b for a, b in codes if a in SUBJECTS))
    said = {f"{season.title()} {year}" for season, _, _, year in re.findall(TERM, words)}
    kind, changes = wish.kind, [c.model_dump() for c in wish.changes]
    wants = re.search(ADD_WORDS, words) or (kind == "pick" and wish.add)
    asks = "?" in question or re.match(r"\s*(what|when|which|who|how|is|are|do|does|did|have)\b", words)
    words = words.replace("\u2019", "'")
    if named and not asks and re.search(NOT_TAKEN, words):
        return "change", [{"do": "remove", "course": code, "term": None, "value": None} for code in named]
    if named and not asks and re.search(TOOK_WORDS, words) and not wants:
        # with no term, "move" asks which one
        kind, changes = "change", [{"do": "add" if said else "move", "course": named[0],
                                    "term": None, "value": None}]
    if named and kind in ("pick", "other") and wants and not re.search(LIKE_WORDS, words):
        kind, changes = "change", [{"do": "add", "course": named[0], "term": None, "value": None}]
    if kind != "change":
        return kind, changes

    if named:
        verbs = {c["do"] for c in changes if c["course"]}
        if len(verbs) == 1 and verbs <= {"add", "move", "remove"}:
            first = next(c for c in changes if c["course"])
            terms = {re.sub(r"\W", "", c["course"]).upper(): c["term"] for c in changes if c["course"]}
            rest = [c for c in changes if not c["course"]]
            changes = [{**first, "course": code, "term": terms.get(code, first["term"])}
                       for code in named] + rest
        else:
            changes = [c for c in changes
                       if not c["course"] or re.sub(r"\W", "", c["course"]).upper() in named]
    for step in changes:
        if step["do"] in ("add", "move") and len(said) == 1:
            step["term"] = next(iter(said))
        elif step["do"] == "add" and not said and not re.search(WHEN_WORDS, words):
            step["term"] = term
    # it also repeats itself, so only the last thing it says about a term counts
    kinds = {c["term"]: c for c in changes if c["do"] in ("study", "coop", "off")}
    kinds = {name: c for name, c in kinds.items() if name in said or not said}
    return kind, [c for c in changes if c["do"] not in ("study", "coop", "off")] + list(kinds.values())


def read_wish(state: HelpState) -> dict:
    """
    Work out what the student wants.

    Args:
        state: Needs question, history, plan, part and term.

    Returns:
        kind, changes, words, area, add, count, part and term. See
        wish_prompt.md.
    """
    if re.search(HELLO, state["question"].lower()):
        return {"kind": "other"}
    idea = find_idea(state["question"], state["history"])
    if idea:
        step = {"do": "add", "course": idea, "term": state["term"], "value": None}
        return {"kind": "change", "changes": [step]}
    plan = state["plan"]
    question = name_terms(state["question"], state["settings"], plan)
    terms = "\n".join(f"{t['name']}: {'co-op' if t['coop'] else ', '.join(plan['plan'][t['name']])}"
                      for t in plan["terms"])
    prompt = WISH_PROMPT.format(specs=", ".join(SPECIALIZATIONS), plan=terms,
                                history="\n".join(state["history"]) or "none",
                                question=question)
    wish = Wish.model_validate(LLM.with_structured_output(Wish).invoke(prompt))
    names = [t["name"] for t in plan["terms"] if not t["coop"]]
    words = question.lower()
    area = wish.area if wish.area and re.search(AREA_WORDS[wish.area], words) else ""
    # the kind they name wins over the spot they tapped
    part = next(iter(list_open(plan, area)), "") if area else state["part"]
    kind, changes = fix_changes(wish, question, state["term"])
    said = [name for name in state["settings"]["past"] if name.lower() in words]
    if kind == "pick" and said:  # that term is over, so they have to say what they took
        kind, changes = "change", [{"do": "add", "course": None, "term": said[0], "value": None}]
    year = re.search(r"\b20\d\d\b", words)
    sequence = re.search(r"\b(?:sequence|seq)\s*#?([1-4])\b", words)
    grade = re.search(r"\b(100|[5-9]\d)\b", words)
    # the small AI drops numbers and mixes up these two, so trust their words
    harder = re.search(r"\b(advanced|enriched|harder)\b", words)
    normal = re.search(r"\b(normal|regular)\b", words)
    for step in changes:
        if step["do"] == "year" and year:
            step["value"] = year.group()
        if step["do"] == "sequence" and sequence:
            step["value"] = sequence.group(1)
        if step["do"] == "grade" and grade:
            step["value"] = grade.group()
        if step["do"] in ("advanced", "normal") and bool(harder) != bool(normal):
            step["do"] = "advanced" if harder else "normal"
    return {"kind": kind, "changes": changes, "words": wish.words, "area": area, "add": wish.add,
            "count": MAX_ADD if re.search(ALL_WORDS, words) else max(1, wish.count), "part": part,
            "term": wish.term if wish.term in names else state["term"]}


def change(state: HelpState) -> dict:
    """
    Do every change the student asked for.

    One that breaks a rule is skipped, and the answer says why.

    Args:
        state: Needs settings and changes.

    Returns:
        The new settings, "answer", and "show", the last term that was
        changed.
    """
    settings, words, show = state["settings"], [], ""
    # classes they already took go first, since those can change what they still need
    steps = sorted(state["changes"],
                   key=lambda step: step["do"] != "add" or step["term"] not in settings["past"])
    for step in steps:
        try:
            settings, said = make_change(settings, step)
            plan = solve(settings)["plan"]
            show = find_term(plan, (step["course"] or "").replace(" ", "").upper()) or step["term"] or show
        except ValueError as error:
            said = str(error)
            gone = [other["course"] for other in steps if other["do"] == "remove"]
            if step["do"] == "add" and gone and re.search(SWAP_WORDS, state["question"], re.I):
                # a swap does both halves or neither, so they never lose a class
                return {"settings": state["settings"], "picks": [], "show": "",
                        "answer": f"{said} So I left {join_names(gone)} where it is."}
        words.append(said)
    # "swap A for B" can mean they don't need A any more
    words = [line if line.split()[0] in settings["auto"] else line.replace(LATER, "") for line in words]
    return {"settings": settings, "picks": [], "show": show,
            "answer": "\n".join(words) or "Tell me which class or term to change."}


def search(state: HelpState) -> dict:
    """
    Find full classes that match the wish and fit the plan.

    Args:
        state: Needs plan, part, area, term, words and history.

    Returns:
        "found", in the same format as in find_electives, and "near",
        False if nothing matched their words.
    """
    if state["area"] and not state["part"]:
        return {"found": [], "near": False}
    found, near = {}, False
    # with no match for their words, show what fits the spot anyway
    for word in [*state["words"], ""]:
        if word == "" and found:
            break
        near = word != "" or not state["words"]
        for hit in find_electives(state["plan"], word, state["part"], state["term"])["found"]:
            right = state["area"] not in ("arts", "science") or counts_for(hit["code"], state["area"])
            if right and not hit["why"] and get_units(hit["code"]) >= 0.5:
                found[hit["code"]] = hit
    # don't show the same ideas twice in a row
    said = " ".join(state["history"])
    fresh = [hit for hit in found.values() if hit["code"] not in said]
    return {"found": fresh or list(found.values()), "near": near}


def choose(state: HelpState) -> dict:
    """
    Let the AI choose the best classes from the ones that were found.

    Args:
        state: Needs question, part, area, found and near.

    Returns:
        "picks", up to 3 of the found classes, and "answer", what the
        goose says.
    """
    if state["area"] and not state["part"]:
        return {"picks": [], "answer": "You have no open spots of that kind."}
    if not state["found"]:
        return {"picks": [], "answer": "Nothing like that fits. Try another word or another term."}
    spot = get_group(state["part"])["name"] if ":" in state["part"] else state["part"] or "any"
    classes = "\n".join(f"{hit['code']}: {hit['name']}" for hit in state["found"])
    prompt = PICK_PROMPT.format(spot=spot, classes=classes, question=state["question"])
    reply = Picks.model_validate(LLM.with_structured_output(Picks).invoke(prompt))

    # only keep real ones from the list, the best one first
    chosen = [course.split(":")[0].replace(" ", "").upper() for course in reply.courses]
    real = {hit["code"]: hit for hit in state["found"]}
    picks = [real[code] for code in dict.fromkeys(chosen) if code in real] or state["found"]
    answer = "These are the closest to what you said." if state["near"] else IDEAS
    return {"picks": picks[:MAX_PICKS], "answer": answer}


def add_picks(state: HelpState) -> dict:
    """
    Put the chosen classes in the plan for the student.

    If they want more than the AI chose, it fills the open spots with
    classes that fit, from as many subjects as it can.

    Args:
        state: Needs settings, plan, picks, area, words, term and count.

    Returns:
        The new settings, "answer", "show" and no picks.
    """
    settings, plan = state["settings"], state["plan"]
    queue = [hit["code"] for hit in state["picks"]]
    added, tried, stuck, last = [], set(), set(), ""
    while len(added) < state["count"]:
        if added and state["area"] and not list_open(plan, state["area"]):
            break
        if not queue and state["count"] > 1:
            open_parts = [p for p in list_open(plan, state["area"]) if p not in stuck]
            if not open_parts:
                break
            queue = find_more(state, plan, open_parts[0], tried)
            if not queue:
                stuck.add(open_parts[0])
                continue
        if not queue:
            break
        course = queue.pop(0)
        tried.add(course)
        try:
            settings, last = put_class(settings, course, state["term"])
        except ValueError:
            continue
        plan = solve(settings)
        added.append(course)
    if not added:
        return {"picks": [], "answer": "Nothing like that fits. Try another word or another term."}
    words = last if len(added) == 1 else f"I added {len(added)} classes. Swap out any you don't like."
    if 1 < len(added) <= MAX_NAMED:
        words = f"I added {join_names([f'{c} to {find_term(plan['plan'], c)}' for c in added])}."
    return {"settings": settings, "picks": [], "answer": words,
            "show": find_term(plan["plan"], added[0])}


def find_more(state: HelpState, plan: dict, part: str, tried: set[str]) -> list[str]:
    """
    Find the next class for one kind of spot.

    Args:
        state: Needs area, words and term.
        plan: The finished state from solve, with what was added so far.
        part: The spot to fill, like "arts".
        tried: Courses that were already added or didn't fit.

    Returns:
        A list with one course code, or an empty one if nothing fits.
    """
    subjects = {get_subject(course) for course in tried}
    spare = []
    for word in [*state["words"], ""]:
        for hit in find_electives(plan, word, part, state["term"])["found"]:
            code = hit["code"]
            wrong = state["area"] in ("arts", "science") and not counts_for(code, state["area"])
            if hit["why"] or wrong or code in tried or get_units(code) < 0.5:
                continue
            spare.append((bool(hit["also"]), get_subject(code) in subjects, len(spare), code))
        if spare and not min(spare)[0]:
            break
    return [min(spare)[-1]] if spare else []


def clean_answer(answer: str) -> str:
    """
    Tidy a reply, and cut it to "I don't know." when the AI isn't sure.

    The small AI likes to say it doesn't know and then guess anyway.

    Args:
        answer: What the AI wrote.

    Returns:
        The answer on one line with no bold or long dashes, or UNSURE.
    """
    answer = re.sub(r"\s+", " ", answer.replace("\u2019", "'").replace("**", "")).strip()
    answer = re.sub(r" ?\u2014 ?", ", ", answer)
    answer = re.sub(r"^(Yes|No) (?=[A-Z])", r"\1. ", answer)
    unsure = re.search(r"\bi (don't|do not) (know|have)\b|\bnot sure\b|\bfacts\b", answer.lower())
    return UNSURE if unsure or not answer else answer


def say_needs(course: str) -> str:
    """
    Say a course's prerequisites the way a person would.

    Args:
        course: A key of CATALOG, like "CS341".

    Returns:
        Text like "CS240 or CS240E, plus MATH239 or MATH249", or "" for
        none.
    """
    groups = prereqs_to_text(CATALOG[course]["prereqs"]).split(" AND ")
    return ", plus ".join(group.strip("()") for group in groups)


def get_facts(course: str) -> str:
    """
    Write down everything the planner knows about one course.

    Args:
        course: A key of CATALOG, like "CS341".

    Returns:
        One fact per line, with the official page's text if it is saved.
    """
    info = CATALOG[course]
    lines = [f"{course} is called {info['name']}.",
             f"Runs in: {join_names([SEASONS[s] for s in info['terms']]) or 'unknown'}",
             f"Prerequisites: {say_needs(course) or 'none'}",
             f"Take at the same time: {', '.join(info.get('coreqs', [])) or 'none'}",
             f"Can't also take: {', '.join(info['antireqs']) or 'none'}",
             f"Units: {get_units(course)}"]
    if info.get("note"):
        lines.append(f"Note: {info['note']}")
    if course in SAVED:
        lines.append(f"Official page: {SAVED[course]}")
    return "\n".join(lines)


def ask_course(question: str, plan: dict | None = None) -> str:
    """
    Answer a question about courses, using only the planner's own facts.

    If they don't name a course, it looks for close ones first.

    Args:
        question: What the student typed, like "What is CS246 about?"
        plan: The finished state from solve, or None if there isn't one yet.

    Returns:
        A short answer with links, or UNSURE.
    """
    named = ["".join(parts).upper() for parts in re.findall(CODE, question)]
    known = [course for course in dict.fromkeys(named) if course in CATALOG][:MAX_PICKS]
    if (named and not known) or re.search(OPINIONS, question.lower()):
        return UNSURE
    known = known or [hit["course"] for hit in search_courses(INDEX, question)
                      if hit["course"] in CATALOG]
    if not known:
        return UNSURE
    facts = "\n\n".join(get_facts(course) for course in known)
    if plan:
        for course in known:
            place = "already finished" if course in plan["transcript"] else find_term(plan["plan"], course)
            facts += f"\n{course} in the student's plan: {place or 'not taken and not in the plan'}"
    prompt = COURSE_PROMPT.format(voice=VOICE, facts=facts, question=question)
    answer = clean_answer(LLM.invoke(prompt).text)
    said = {"".join(parts).upper() for parts in re.findall(CODE, answer)}
    real = {"".join(parts).upper() for parts in re.findall(CODE, facts)}
    if answer == UNSURE or not said <= real:
        return UNSURE
    links = [course for course in known if course in said] or (known if named else [])
    return answer + "".join(f" [{course}]({CATALOG[course]['link']})" for course in links)


def answer_course(state: HelpState) -> dict:
    """
    Answer a question about a course.

    Args:
        state: Needs question and plan.

    Returns:
        A dict with "answer", and no picks.
    """
    return {"answer": ask_course(state["question"], state["plan"]), "picks": []}


def answer_other(state: HelpState) -> dict:
    """
    Answer hi and thanks, and say "I don't know." to anything else.

    Args:
        state: Needs question.

    Returns:
        A dict with "answer", and no picks.
    """
    hello = re.search(HELLO, state["question"].lower())
    return {"answer": "Honk! What should we change?" if hello else UNSURE, "picks": []}


def answer_plan(state: HelpState) -> dict:
    """
    Answer a question about the student's own plan.

    Args:
        state: Needs question and plan.

    Returns:
        A dict with "answer", and no picks.
    """
    if re.search(OPINIONS, state["question"].lower()):
        return {"answer": UNSURE, "picks": []}
    plan = state["plan"]
    special = plan["special"]
    groups = special["groups"] if special else []
    names = {**{p["id"]: p["name"] for p in plan["degree"]["parts"]}, "deep": "Arts or science, 200 and up",
             "arts2": "Arts and business, 200 and up", "science2": "Science, 200 and up"}
    still = [(g["open"], g["name"]) for g in groups if g["open"]]
    still += [(n, names[part]) for part, n in plan["degree"]["left"].items() if n]
    most = sorted(still, reverse=True)[:2]
    parts = {p["id"]: p["open"] for p in plan["degree"]["parts"]}
    breadth = 8 - parts["arts"] - parts["science"] - parts["either"]
    depth = int(plan["degree"]["deep"] / 0.5)
    prompt = PLAN_PROMPT.format(
        voice=VOICE, special=special["name"] if special else "none",
        finished=", ".join(plan["transcript"]) or "nothing yet", plan=plan["plan"],
        total=sum(n for n, _ in still), open="; ".join(f'"{name}" ({n} left)' for n, name in most) or "none",
        units=plan["degree"]["units"],
        breadth="done" if breadth >= 8 else f"not done, {breadth} of 8 arts and science classes picked",
        depth="done" if depth >= 2 else f"not done, {depth} of 2 classes at 200-level or higher picked",
        end=next((t["name"] for t in reversed(plan["terms"]) if not t["coop"]), "unknown"),
        question=state["question"])
    return {"answer": clean_answer(LLM.invoke(prompt).text), "picks": []}


def next_step(state: HelpState) -> str:
    """
    Decide which node can help.

    Args:
        state: Needs kind.

    Returns:
        "change", "search", "answer_course", "answer_plan" or
        "answer_other", the name of the next node.
    """
    return {"change": "change", "pick": "search",
            "course": "answer_course", "plan": "answer_plan",
            "other": "answer_other"}[state["kind"]]


def after_choice(state: HelpState) -> str:
    """
    Decide if the chosen classes go straight into the plan.

    Args:
        state: Needs add and picks.

    Returns:
        "add_picks" if the student asked for that, or END.
    """
    return "add_picks" if state["add"] and state["picks"] else END


def mk_helper() -> CompiledStateGraph:
    """
    Build the LangGraph helper.

    It sorts the message, then changes the plan, finds classes, answers
    about a course, answers about the plan, or says it doesn't know.

    Returns:
        The graph, ready for .invoke({"question": "...", "history": [],
        "settings": settings, "plan": state, "part": "", "term": ""}).
        plan is the finished state from solve(settings).
    """
    builder = StateGraph(HelpState)
    builder.add_node(read_wish)
    builder.add_node(change)
    builder.add_node(search)
    builder.add_node(choose)
    builder.add_node(add_picks)
    builder.add_node(answer_course)
    builder.add_node(answer_plan)
    builder.add_node(answer_other)

    builder.add_edge(START, "read_wish")
    builder.add_conditional_edges("read_wish", next_step,
                                  ["change", "search", "answer_course", "answer_plan",
                                   "answer_other"])
    builder.add_edge("search", "choose")
    builder.add_conditional_edges("choose", after_choice, ["add_picks", END])
    builder.add_edge("change", END)
    builder.add_edge("add_picks", END)
    builder.add_edge("answer_course", END)
    builder.add_edge("answer_plan", END)
    builder.add_edge("answer_other", END)
    return builder.compile()


HELPER = mk_helper()

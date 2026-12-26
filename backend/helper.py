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

from agent import LLM, TakenCourse, ai
from changes import join_names, make_change, put_class
from full_plan import CATALOG, find_electives, get_subject, solve
from graduation import counts_for, get_units
from planner import find_term
from rules import prereqs_to_text
from sequences import SEQUENCES
from specializations import SPECIALIZATIONS, get_group

PROMPTS = Path(__file__).parent / "prompts"
READ_PROMPT = (PROMPTS / "read_prompt.md").read_text()
WISH_PROMPT = (PROMPTS / "wish_prompt.md").read_text()
PICK_PROMPT = (PROMPTS / "pick_prompt.md").read_text()
PLAN_PROMPT = (PROMPTS / "plan_prompt.md").read_text()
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
    kind: Literal["change", "pick", "course", "plan"]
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


def read_wish(state: HelpState) -> dict:
    """
    Work out what the student wants.

    Args:
        state: Needs question, history, plan, part and term.

    Returns:
        kind, changes, words, area, add, count, part and term. See
        wish_prompt.md.
    """
    idea = find_idea(state["question"], state["history"])
    if idea:
        step = {"do": "add", "course": idea, "term": state["term"], "value": None}
        return {"kind": "change", "changes": [step]}
    plan = state["plan"]
    terms = "\n".join(f"{t['name']}: {'co-op' if t['coop'] else ', '.join(plan['plan'][t['name']])}"
                      for t in plan["terms"])
    prompt = WISH_PROMPT.format(specs=", ".join(SPECIALIZATIONS), plan=terms,
                                history="\n".join(state["history"]) or "none",
                                question=state["question"])
    wish = Wish.model_validate(LLM.with_structured_output(Wish).invoke(prompt))
    names = [t["name"] for t in plan["terms"] if not t["coop"]]
    words = state["question"].lower()
    area = wish.area if wish.area and re.search(AREA_WORDS[wish.area], words) else ""
    # the kind they name wins over the egg they tapped
    part = next(iter(list_open(plan, area)), "") if area else state["part"]
    changes = [c.model_dump() for c in wish.changes]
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
    return {"kind": wish.kind, "changes": changes, "words": wish.words, "area": area, "add": wish.add,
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
    for step in state["changes"]:
        try:
            settings, said = make_change(settings, step)
            plan = solve(settings)["plan"]
            show = find_term(plan, (step["course"] or "").replace(" ", "").upper()) or step["term"] or show
        except ValueError as error:
            said = str(error)
        words.append(said)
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


def answer_course(state: HelpState) -> dict:
    """
    Answer a question about one course from the official pages.

    If the search finds other courses instead, it gives the course's rules.

    Args:
        state: Needs question.

    Returns:
        A dict with "answer", and no picks.
    """
    named = ["".join(parts).upper() for parts in re.findall(CODE, state["question"])]
    course = next((c for c in named if c in CATALOG), "")
    answer = ai(state["question"])
    if course and course not in answer.replace(" ", ""):
        # the search doesn't have this course, so give its rules
        info = CATALOG[course]
        needs = prereqs_to_text(info["prereqs"])
        runs = join_names([SEASONS[s] for s in info["terms"]])
        answer = (f"{course} is {info['name']}. It runs in {runs}."
                  + (f" You need {needs} first." if needs else "") + f" [Course page]({info['link']})")
    return {"answer": answer, "picks": []}


def answer_plan(state: HelpState) -> dict:
    """
    Answer a question about the student's own plan.

    Args:
        state: Needs question and plan.

    Returns:
        A dict with "answer", and no picks.
    """
    plan = state["plan"]
    special = plan["special"]
    groups = special["groups"] if special else []
    names = {**{p["id"]: p["name"] for p in plan["degree"]["parts"]}, "deep": "Arts or science, 200 and up",
             "arts2": "Arts and business, 200 and up", "science2": "Science, 200 and up"}
    still = [f"{g['open']} of {g['name']}" for g in groups if g["open"]]
    parts = {p["id"]: p["open"] for p in plan["degree"]["parts"]}
    breadth = 8 - parts["arts"] - parts["science"] - parts["either"]
    still += [f"{n} of {names[part]}" for part, n in plan["degree"]["left"].items() if n]
    prompt = PLAN_PROMPT.format(special=special["name"] if special else "none",
                                finished=", ".join(plan["transcript"]) or "nothing yet",
                                plan=plan["plan"],
                                open="; ".join(still) or "nothing",
                                units=plan["degree"]["units"], breadth=breadth,
                                depth=int(plan["degree"]["deep"] / 0.5),
                                end=next((t["name"] for t in reversed(plan["terms"])
                                          if not t["coop"]), "unknown"),
                                question=state["question"])
    return {"answer": LLM.invoke(prompt).text, "picks": []}


def next_step(state: HelpState) -> str:
    """
    Decide which node can help.

    Args:
        state: Needs kind.

    Returns:
        "change", "search", "answer_course" or "answer_plan", the name of
        the next node.
    """
    return {"change": "change", "pick": "search",
            "course": "answer_course", "plan": "answer_plan"}[state["kind"]]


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
    about a course, or answers about the plan.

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

    builder.add_edge(START, "read_wish")
    builder.add_conditional_edges("read_wish", next_step,
                                  ["change", "search", "answer_course", "answer_plan"])
    builder.add_edge("search", "choose")
    builder.add_conditional_edges("choose", after_choice, ["add_picks", END])
    builder.add_edge("change", END)
    builder.add_edge("add_picks", END)
    builder.add_edge("answer_course", END)
    builder.add_edge("answer_plan", END)
    return builder.compile()


HELPER = mk_helper()

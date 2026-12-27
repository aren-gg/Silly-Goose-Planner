"""
Plan a whole degree: every year, the student's own moves, and electives.

Uses undergrad_plan for each term and check_degree for the graduation rules.
"""
import json
import re
from pathlib import Path

from agent import COURSES, add_term
from graduation import (CORE, DEGREE_UNITS, ELECTIVES, TERM_COURSES, TERM_UNITS,
                        check_degree, counts_for, get_level, get_required, get_units, is_advanced,
                        is_open, needs_level, place_slots)
from planner import (check_plan, coreqs_met, could_not_place, drop_course,
                     find_term, undergrad_plan)
from rules import has_antireq, prereqs_to_text
from sequences import LEVELS, YEARS, get_kind, get_labels, starts_at
from specializations import SPECIALIZATIONS, check_specialization

# every course we have rules for: the required ones, then the electives
CATALOG = {**COURSES, **ELECTIVES}
MAX_TERMS = 18     # a co-op degree takes 14 terms
MAX_COOPS = 6
MIN_COOPS = 5      # what the co-op degree needs
LOADS = (3, 4, 5)  # classes in a term, lightest first
MAX_FOUND = 5
MAX_LOOKS = 12     # how many courses to try in a search
# subject code -> its name, like "PSYCH" -> "psychology", so people can search by name
SUBJECTS = json.loads((Path(__file__).parent / "subjects.json").read_text())


def get_subject(course: str) -> str:
    """
    Get the letters at the start of a course code.

    Args:
        course: Course code, like "MATH138".

    Returns:
        The subject, like "MATH".
    """
    return re.match(r"[A-Z]*", course)[0]


def when(name: str) -> int:
    """
    Turn a term name into a number, so terms can be compared.

    Args:
        name: Term name, like "Fall 2027".

    Returns:
        A number that is always bigger for a later term. Raises
        ValueError if it isn't a term name.
    """
    try:
        season, year = name.split()
        return int(year) * 3 + ("Winter", "Spring", "Fall").index(season)
    except ValueError:
        raise ValueError(f"{name} is not a term.") from None


def get_term_level(state: dict, name: str) -> int:
    """
    Count the study terms a student has finished before a term.

    Args:
        state: Planner settings from read_settings.
        name: Term name, like "Fall 2027".

    Returns:
        0 for 1A, 1 for 1B, 2 for 2A, and so on.
    """
    done = round(sum(get_units(c) for c in state["transcript"]) / (TERM_COURSES * 0.5))
    if state.get("level"):
        done = max(done, LEVELS.index(state["level"]))
    return done + sum(when(t["name"]) < when(name) and not t["coop"] for t in state["terms"])


def met_by(group: dict[str, int], taken: dict[str, int]) -> str | None:
    """
    Find the course that meets one group of prerequisites.

    Args:
        group: One dict from "prereqs", like {"CS135": 60, "CS145": 0}.
        taken: Course -> grade, for courses already taken.

    Returns:
        The first course that is good enough, or None if none is.
    """
    for course in group:
        if course in taken and taken[course] >= group[course]:
            return course
    return None


def plan_term(state: dict, taken: dict, term: dict) -> list[str]:
    """
    Pick one term's classes with undergrad_plan, and keep the load legal.

    A term holds at most 2.75 units, so CS136L fits on top of five
    classes. One spot in every term is kept for an elective, unless the
    student moved the required classes there.

    Args:
        state: Planner settings from read_settings.
        taken: Course -> grade, for everything before this term.
        term: The term to fill, same format as in undergrad_plan.

    Returns:
        The classes for this term, or ["co-op"].
    """
    name = term["name"]
    if term["coop"]:
        return ["co-op"]
    level = get_term_level(state, name)
    ready = [c for c in state["requirements"]
             if c in state["courses"] and c not in taken and needs_level(c) <= level
             and (c not in state["after"] or when(state["after"][c]) <= when(name))]
    while True:
        small = sum(get_units(c) < 0.5 for c in ready)
        for most in range(state["load"] + small, 0, -1):
            picks = undergrad_plan(taken, state["courses"], ready, [term],
                                   most, state["exp_grade"])[name]
            if sum(get_units(c) for c in picks) <= TERM_UNITS:
                break
        core = [c for c in picks if (c in CORE or c in state["auto"]) and get_units(c) >= 0.5]
        movable = [c for c in core if state["after"].get(c) != name]
        if len(core) < state["load"] or not movable:
            return picks
        ready.remove(movable[-1])


def mk_moved_plan(state: dict, start: dict | None = None) -> dict:
    """
    Make a plan that keeps the student's own moves.

    A moved class is left out until its term comes up.

    Args:
        state: Planner settings from read_settings. after is course ->
            earliest term, like {"CS246": "Spring 2028"}.
        start: Terms that are already planned and must stay the same,
            term name -> courses. None means plan every term.

    Returns:
        A dict with "plan", in the same format as undergrad_plan.
    """
    taken = dict(state["transcript"])
    plan = dict(start or {})
    for term in state["terms"]:
        name = term["name"]
        if name not in plan:
            plan[name] = plan_term(state, taken, term)
        if not term["coop"]:
            for course in plan[name]:
                taken[course] = state["exp_grade"]
    return {"plan": plan}


def review_plan(state: dict) -> dict:
    """
    Check a plan's rules, then check it against the graduation rules.

    Args:
        state: Planner settings from read_settings, plus the plan.

    Returns:
        problems, missing, degree, special, slots and no_room. degree is
        from check_degree. special is from check_specialization. slots
        and no_room are from place_slots.
    """
    planned = [c for t in state["terms"] if not t["coop"] for c in state["plan"][t["name"]]]
    have = [*state["transcript"], *planned]
    degree = check_degree(have, state["spec"])
    special = check_specialization(state["spec"], have)
    slots, no_room = place_slots(state, degree, special)
    return {"problems": check_plan(state["plan"], state["transcript"], state["courses"],
                                   state["terms"], state["exp_grade"]),
            "missing": could_not_place(state["plan"], state["requirements"]),
            "degree": degree, "special": special, "slots": slots, "no_room": no_room}


def grow(state: dict) -> dict:
    """
    Add the next term to the plan.

    If the student does co-op, every other new term is a co-op term.

    Args:
        state: Planner settings from read_settings.

    Returns:
        A dict with "terms", the old terms plus one more.
    """
    terms = state["terms"]
    coops = sum(t["coop"] for t in terms)
    done = list(state["past"].values()).count("coop")
    while True:
        terms = add_term({"terms": terms})["terms"]
        if terms[-1]["name"] not in state["off"]:
            break
    kept = [t for t in terms if t["name"] not in state["off"]]
    if 0 < coops < MAX_COOPS - done and not state["terms"][-1]["coop"]:
        kept[-1] = {**kept[-1], "coop": True}
    return {"terms": kept}


def wants_more(state: dict) -> bool:
    """
    Check if one more term could help.

    Args:
        state: Planner settings, the plan and everything from review_plan.
            "fixed" is True if the terms must stay as they are.

    Returns:
        True if something still needs a spot and there can be more terms.
    """
    if state.get("fixed") or len(state["terms"]) >= MAX_TERMS:
        return False
    study = [t["name"] for t in state["terms"] if not t["coop"]]
    stuck = len(study) > 3 and not any(state["plan"][name] for name in study[-3:])
    return state["no_room"] > 0 or not study or bool(state["missing"]) and not stuck


def solve(settings: dict) -> dict:
    """
    Plan, check, and add terms until everything has a spot.

    Args:
        settings: Planner settings from read_settings.

    Returns:
        The finished state: the settings, plus plan and everything from
        review_plan.
    """
    state = dict(settings)
    # a class can be moved to a term that was added later, so add those terms first
    last = max((when(name) for name in state["after"].values()), default=0)
    while when(state["terms"][-1]["name"]) < last and len(state["terms"]) < MAX_TERMS:
        state.update(grow(state))
    while True:
        state.update(mk_moved_plan(state))
        state.update(review_plan(state))
        if not wants_more(state):
            return state
        state.update(grow(state))


def solve_drop(state: dict, course: str) -> dict:
    """
    Plan again after dropping one course.

    Args:
        state: The finished state from solve. It is not changed.
        course: Course to drop, like "MATH138".

    Returns:
        A new finished state.
    """
    new = dict(state)
    new["closed"] = find_term(state["plan"], course)
    before = [t for t in state["terms"] if when(t["name"]) <= when(new["closed"])]
    kept = drop_course(course, state["plan"], state["transcript"], state["courses"],
                       state["requirements"], before, TERM_COURSES, state["exp_grade"])
    while True:
        new.update(mk_moved_plan(new, kept))
        new.update(review_plan(new))
        if not wants_more(new):
            return new
        new.update(grow(new))


def try_move(state: dict, course: str, name: str) -> dict | None:
    """
    Try putting one planned class in another term.

    Args:
        state: The finished state from solve.
        course: Course to move, like "CS246".
        name: Term to put it in, like "Spring 2028".

    Returns:
        A new finished state, or None if the move breaks a rule or
        leaves a class out.
    """
    # classes that must be taken together move together
    group = [course] + [c for c in CATALOG[course].get("coreqs", []) if c in state["requirements"]]
    after = {**state["after"], course: name}
    for partner in group[1:]:
        if partner in after and when(after[partner]) > when(name):
            after[partner] = name

    new = {**state, "after": after,
           "requirements": group + [c for c in state["requirements"] if c not in group]}
    new.update(mk_moved_plan(new))
    if find_term(new["plan"], course) != name:
        return None
    new.update(review_plan(new))
    if new["problems"] or not set(new["missing"]) <= set(state["missing"]):
        return None
    return new


def why_not(state: dict, course: str, term: dict) -> str:
    """
    Say in a few words why a class can't move to a term.

    Args:
        state: The finished state from solve.
        course: Course to move, like "CS246".
        term: The term it can't go in, same format as in undergrad_plan.

    Returns:
        The reason, like "Needs CS136 first".
    """
    if term["coop"]:
        return "You're at work"
    if term["season"] not in CATALOG[course]["terms"]:
        return "It doesn't run then"
    taken = dict(state["transcript"])
    for other in state["terms"]:
        if when(other["name"]) < when(term["name"]) and not other["coop"]:
            for planned in state["plan"][other["name"]]:
                taken[planned] = state["exp_grade"]
    if needs_level(course) > get_term_level(state, term["name"]):
        return f"You must be in {CATALOG[course]['level']} first"
    for group in CATALOG[course]["prereqs"]:
        if not met_by(group, taken):
            # name the class from their own plan if there is one
            mine = [c for c in group if find_term(state["plan"], c)]
            return f"Needs {(mine or list(group))[0]} first"
    return "Another class would lose its spot"


def why_missing(course: str, state: dict) -> str:
    """
    Say in one sentence why a course is not in the plan.

    Args:
        course: Course code, like "CS246".
        state: The finished state from solve.

    Returns:
        The reason, like "You would still need (CS136 or CS146)."
    """
    if course not in CATALOG:
        return f"I don't have its rules yet. It may not run any more, or it isn't open to CS students."

    info = CATALOG[course]
    taken = dict(state["transcript"])
    for courses in state["plan"].values():
        for planned in courses:
            if planned in CATALOG:
                taken[planned] = state["exp_grade"]

    if has_antireq(taken, info):
        clashes = [c for c in info["antireqs"] if c in taken]
        return f"You can't get credit for it and {' or '.join(clashes)}."

    unmet = [group for group in info["prereqs"] if not met_by(group, taken)]
    if unmet:
        return f"You would still need {prereqs_to_text(unmet)}."

    if not coreqs_met(course, [], taken, CATALOG):
        coreqs = info["coreqs"]
        if any(c in state["requirements"] for c in coreqs):
            return f"It goes in the same term as {' or '.join(coreqs)}, and they don't both fit."
        return f"It has to be taken with {' or '.join(coreqs)}. Add that to the classes you want."
    if needs_level(course):
        return f"You have to be in {info['level']} first."
    return "No study term had room for it when it was offered."


def find_spots(state: dict) -> dict:
    """
    List where each planned class can go.

    Args:
        state: The finished state from solve.

    Returns:
        Course -> term name -> "" if it fits, or why not, like
            {"CS246": {"Fall 2027": "", "Spring 2027": "You're at work"}}
    """
    spots = {}
    for term in state["terms"]:
        for course in [] if term["coop"] else state["plan"][term["name"]]:
            spots[course] = {}
            for other in state["terms"]:
                if other["name"] != term["name"]:
                    fits = not other["coop"] and try_move(state, course, other["name"])
                    spots[course][other["name"]] = "" if fits else why_not(state, course, other)
    return spots


def list_moves(old: dict, new: dict) -> list[dict]:
    """
    List every class that changed terms between two plans.

    Args:
        old: The finished state before the change.
        new: The finished state after the change.

    Returns:
        One dict per moved class, like
            [{"course": "CS246", "from": "Fall 2027", "to": "Spring 2028"}]
            to is None if the class no longer fits.
    """
    moves = []
    for course in old["requirements"]:
        before, now = find_term(old["plan"], course), find_term(new["plan"], course)
        if before != now:
            moves.append({"course": course, "from": before, "to": now})
    return moves


def find_fit(state: dict, course: str, rooms: list[dict],
             before: dict[str, dict]) -> tuple[str | None, str]:
    """
    Find the first term with room that a new class fits in.

    Args:
        state: The finished state from solve.
        course: Course to add, like "PSYCH101".
        rooms: The terms to try, in order.
        before: Term name -> transcript before that term.

    Returns:
        The term name and "", or None and why it doesn't fit.
    """
    have = [*state["transcript"], *state["requirements"]]
    info, why = CATALOG[course], "None of your open spots work"
    clash = [c for c in have if c in info["antireqs"]
             or course in CATALOG.get(c, {}).get("antireqs", [])]
    if clash:
        return None, f"No credit with {sorted(clash)[0]}"
    for term in rooms:
        name, past = term["name"], before[term["name"]]
        if term["season"] not in info["terms"]:
            why = "It doesn't run then"
        elif needs_level(course) > get_term_level(state, name):
            why = f"You must be in {info['level']} first"
        elif unmet := [g for g in info["prereqs"] if not met_by(g, past)]:
            why = f"Needs {prereqs_to_text(unmet[:1])[1:-1].split(' or ')[0]} first"
        elif not coreqs_met(course, state["plan"][name], past, CATALOG):
            why = f"Take it with {info['coreqs'][0]}"
        else:
            return name, ""
    return None, why


def find_needed(course: str, have: list[str], tries: int = 4) -> list[str] | None:
    """
    List the extra classes a course needs that the student doesn't have.

    Picks the choice that needs the fewest more classes.

    Args:
        course: Course code, like "CS488".
        have: Every course finished or planned.
        tries: How many steps back to look.

    Returns:
        The classes in the order to take them, like ["CS370"]. Empty
        means nothing is needed. None means there is no way in.
    """
    info = CATALOG[course]
    needed = []
    for group in [*info["prereqs"], *([info["coreqs"]] if info.get("coreqs") else [])]:
        if any(c in have or c in needed for c in group):
            continue
        ways = []
        for option in group:
            if tries and option in CATALOG and not has_antireq(dict.fromkeys(have, 0), CATALOG[option]):
                more = find_needed(option, [*have, *needed], tries - 1)
                if more is not None:
                    ways.append([*more, option])
        if not ways:
            return None
        needed += min(ways, key=len)
    return needed


def add_course(state: dict, course: str, wanted: str) -> dict | None:
    """
    Add a course and the classes it needs first.

    If the wanted term can't take it, any term will do. The student's other
    picks may move to make room. A new term is the last thing it tries.

    Args:
        state: The finished state from solve. It is not changed.
        course: Course to add, like "CS484".
        wanted: The best term for it, like "Fall 2029". Empty means any.

    Returns:
        A new finished state, or None if it can't fit.
    """
    also = find_needed(course, [*state["transcript"], *state["requirements"]])
    if also is None:
        return None
    old = state["requirements"]
    # first keep every pick where it is, then let the student's own picks move
    fixed = {c: name for c, name in state["after"].items() if c in state["auto"]}
    end, front = [*old, *also, course], [*also, course, *old]
    tries = [(end, state["after"], True), (front, fixed, True), (end, state["after"], False),
             (front, fixed, False)]
    if wanted:
        tries.insert(0, (end, {**state["after"], course: wanted}, True))

    for wants, after, same_terms in tries:
        new = solve({**state, "requirements": wants, "after": after, "fixed": same_terms,
                     "courses": {c: CATALOG[c] for c in wants if c in CATALOG}})
        if (find_term(new["plan"], course) and not new["problems"]
                and set(new["missing"]) <= set(state["missing"]) and new["no_room"] <= state["no_room"]):
            return new
    return None


def list_required(transcript: dict, spec: str, wants: list[str] | None = None) -> list[str]:
    """
    List every class the student has to take, in the order to take them.

    A specialization class is on the list only if there is no choice. The
    choices stay open for the student to pick.

    Args:
        transcript: Course -> grade, for courses already taken.
        spec: The specialization, like "ai". Empty means none.
        wants: The classes in the plan. A harder version in here, like
            CS240E, takes the place of the usual one.

    Returns:
        Course codes, like ["CS136", "CS136L", ..., "CS486", "CS492"].
    """
    needed = [next((c for c in row if c in (wants or []) and is_advanced(c)), row[0])
              for row in get_required(spec) if not any(c in transcript for c in row)]
    if not spec:
        return needed
    for group in check_specialization(spec, list(transcript))["groups"]:
        options = []
        for course in group["options"]:
            if (course in CATALOG and is_open(course, spec)
                    and find_needed(course, [*transcript, *needed]) is not None):
                options.append(course)
        if group["open"] and len(options) <= group["open"]:
            for course in options:
                if course not in needed:
                    needed += [*find_needed(course, [*transcript, *needed]), course]
    return needed


def list_terms(first: str, last: str) -> list[str]:
    """
    List every term name from one term to another.

    Args:
        first: The first term, like "Winter 2027".
        last: The last term, like "Fall 2027".

    Returns:
        The names in order, like ["Winter 2027", "Spring 2027", "Fall 2027"].
    """
    seasons = ("Winter", "Spring", "Fall")
    return [f"{seasons[n % 3]} {n // 3}" for n in range(when(first), when(last) + 1)]


def list_patterns(names: list[str], coop: bool, done: int = 0) -> list[list[str]]:
    """
    List the ways to split the terms into study, co-op and time off.

    Args:
        names: Term names in order, from list_terms.
        coop: True if the student is in co-op.
        done: How many work terms they already finished.

    Returns:
        One list per way, the best way first. Each has "study", "coop" or
        "off" for every term, like ["study", "coop", "study"].
    """
    ways = []
    if coop:
        # work terms take turns with study terms, counting back from the last one
        for works in range(min(max(0, MAX_COOPS - done), (len(names) - 1) // 2), -1, -1):
            work = {len(names) - 2 - 2 * i for i in range(works)}
            ways.append(["coop" if i in work else "study" for i in range(len(names))])
        return ways
    springs = [i for i, name in enumerate(names) if name.startswith("Spring")]
    for used in range(len(springs) + 1):
        ways.append(["off" if i in springs[used:] else "study" for i in range(len(names))])
    return ways


def lay_out(settings: dict, first: str, year: int, coop: bool) -> dict:
    """
    Plan every term from now until the student graduates.

    Tries the calmest way first, and stops at the first one where every
    class fits. If none do, it tries the next year.

    Args:
        settings: Planner settings, without terms and load.
        first: The next term, like "Winter 2027".
        year: The year the student wants to graduate, like 2030.
        coop: True if the student is in co-op.

    Returns:
        "terms", each with name, season and kind ("study", "coop" or
        "off"), and "load", the most classes in a term.
    """
    if coop and settings.get("sequence"):
        return follow_sequence(settings, first, year)
    units = sum(get_units(c) for c in settings["transcript"])
    done = list(settings["past"].values()).count("coop")
    tries = []
    for season in ("Winter", "Spring", "Fall"):
        names = list_terms(first, f"{season} {year}")
        if not 0 < len(names) <= MAX_TERMS:
            continue
        for way in list_patterns(names, coop, done):
            enough = not coop or way.count("coop") >= min(MIN_COOPS - done, (len(names) - 1) // 2)
            tries += [(not enough, names, way, load) for load in LOADS
                      if way.count("study") * load * 0.5 + units >= DEGREE_UNITS - 1]
    tries.sort(key=lambda t: t[0])  # ways with enough work terms first

    for _, names, way, load in tries:
        state = solve({**settings, **mk_terms(names, way), "load": load, "fixed": True})
        if not (state["missing"] or state["no_room"] or state["problems"]):
            break
    else:
        if len(list_terms(first, f"Winter {year + 1}")) <= MAX_TERMS:
            return lay_out(settings, first, year + 1, coop)  # too soon, so try the next year
        names = [first, *list_terms(first, f"Fall {year}")[1:MAX_TERMS]]
        way, load = list_patterns(names, coop, done)[-1], TERM_COURSES
        state = solve({**settings, **mk_terms(names, way), "load": load})
    return list_layout(state, names, load)


def follow_sequence(settings: dict, first: str, year: int) -> dict:
    """
    Lay out the terms the way the student's co-op sequence says.

    If their classes don't fit by the year they want, it tries the same
    sequence a year later. The last thing it tries is adding study terms.

    Args:
        settings: Planner settings, without terms and load. It needs
            sequence.
        first: The next term, like "Winter 2027".
        year: The year the student wants to graduate, like 2031.

    Returns:
        The same as lay_out.
    """
    # the sequence can't start after the next term, because they're already in school
    latest = (when(first) - when("Fall 0")) // 3 + YEARS
    for end in range(min(year, latest), latest + 1):
        labels = get_labels(settings["sequence"], end)
        names = [name for name in labels if when(name) >= when(first)]
        way = [get_kind(labels[name]) for name in names]
        if "study" not in way:
            continue
        for load in LOADS:
            state = solve({**settings, **mk_terms(names, way), "load": load, "fixed": True})
            if not (state["missing"] or state["no_room"] or state["problems"]):
                return list_layout(state, names, load)
        if starts_at(labels, first) == settings["level"]:
            break  # this is the chart they're really on, so add terms after it
    state = solve({**settings, **mk_terms(names, way), "load": TERM_COURSES})
    return list_layout(state, names, TERM_COURSES)


def list_layout(state: dict, names: list[str], load: int) -> dict:
    """
    List what every term of a finished plan is for.

    Args:
        state: The finished state from solve.
        names: The terms that were planned, with the ones off school.
        load: The most classes in a term.

    Returns:
        "terms" and "load", the same as lay_out.
    """
    names = names + [t["name"] for t in state["terms"] if t["name"] not in names]
    kinds = {t["name"]: "coop" if t["coop"] else "study" for t in state["terms"]}
    return {"terms": [{"name": name, "season": name[0], "kind": kinds.get(name, "off")}
                      for name in names], "load": load}


def mk_terms(names: list[str], way: list[str]) -> dict:
    """
    Turn one way to split the terms into planner settings.

    Args:
        names: Term names in order, from list_terms.
        way: One list from list_patterns.

    Returns:
        A dict with "terms", in the same format as undergrad_plan, and
        "off", the names of the terms away from school.
    """
    return {"terms": [{"name": name, "season": name[0], "coop": kind == "coop"}
                      for name, kind in zip(names, way) if kind != "off"],
            "off": [name for name, kind in zip(names, way) if kind == "off"]}


def find_electives(state: dict, typed: str, part: str, wanted: str) -> dict:
    """
    Search every course, and say where each one could go.

    Args:
        state: The finished state from solve.
        typed: What to look for, like "psych" or "CS 348". Empty shows
            a mix of subjects.
        part: The kind of spot to fill, from counts_for in graduation.py.
            Empty means any.
        wanted: The term to fill, like "Fall 2027". Empty means any with
            room.

    Returns:
        "found", up to MAX_FOUND courses with the ones that fit first, and
        "count", how many matched. Each one found is like
            {"code": "CS484", "name": "...", "term": "Fall 2029", "why": "",
             "also": ["CS370"]}
            also is the classes it needs first that aren't in the plan.
    """
    typed = typed.lower().strip()
    rooms = [t for t in state["terms"] if not t["coop"] and (t["name"] == wanted if wanted
             else state["slots"][t["name"]])]
    have = set(state["transcript"]) | set(state["requirements"])

    before, taken = {}, dict(state["transcript"])
    for term in state["terms"]:
        before[term["name"]] = dict(taken)
        if not term["coop"]:
            taken.update(dict.fromkeys(state["plan"][term["name"]], state["exp_grade"]))

    # courses that count for the specialization only if another one doesn't
    blocked = {c for same in (SPECIALIZATIONS[state["spec"]]["one_of"] if ":" in part else [])
               if have & set(same) for c in same}

    code = typed.replace(" ", "").upper()
    hits = []
    for course, info in CATALOG.items():
        # a harder class only shows up if they ask for it
        asked = len(code) > 5 and course.startswith(code) or typed in ("advanced", "enriched")
        if is_advanced(course) and not asked:
            continue
        if (course in have or part and not counts_for(course, part)
                or not is_open(course, state["spec"]) or course in blocked):
            continue
        title = info["name"].lower()
        if not typed:
            rank = 0
        elif course.startswith(code):
            rank = 0
        elif title.startswith(typed) or f" {typed}" in title:
            rank = 1
        elif typed in SUBJECTS.get(get_subject(course), ""):
            rank = 2
        else:
            continue
        term, why = find_fit(state, course, rooms, before)
        hits.append((bool(why), rank, get_level(course), course, term, why))
    hits.sort(key=lambda h: h[:4])
    if not typed:  # show a mix of subjects before they search
        seen, mix = set(), []
        for hit in hits:
            subject = get_subject(hit[3])
            if subject not in seen or part.startswith("cs"):
                seen.add(subject)
                mix.append(hit)
        hits = mix

    found = []
    looks = 0
    for _, _, _, course, term, why in hits:
        if len(found) == MAX_FOUND:
            break
        also = []
        new = add_course(state, course, wanted) if looks < MAX_LOOKS else None
        looks += 1
        if new:
            term, why = find_term(new["plan"], course), ""
            also = [c for c in new["requirements"] if c not in state["requirements"] and c != course]
        else:
            term, why = None, why or "It doesn't fit"
        found.append({"code": course, "name": CATALOG[course]["name"],
                      "term": term, "why": why, "also": also})
    found.sort(key=lambda hit: bool(hit["why"]))
    return {"found": found, "count": len(hits)}

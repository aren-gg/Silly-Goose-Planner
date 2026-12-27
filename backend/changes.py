"""
Every change a student can make to a plan.

The page and the AI both use these, so they always follow the same rules.
Each one takes planner settings and gives back new ones. A change that
breaks a rule raises a ValueError the student can read.
"""
import re

from full_plan import (CATALOG, MAX_TERMS, add_course, lay_out, list_moves, list_required,
                       solve, try_move, when, why_not)
from graduation import list_advanced
from planner import find_term
from rules import prereqs_to_text
from sequences import SEQUENCES
from specializations import SPECIALIZATIONS

MAX_YEARS = 5
LATER = " You need it to graduate, so add it back later."
KINDS = {"study": "a study term", "coop": "a co-op term", "off": "off"}


def join_names(names: list[str]) -> str:
    """
    Write a list the way people say it.

    Args:
        names: Words or course codes, like ["CS341", "CS350"].

    Returns:
        One line, like "CS341 and CS350".
    """
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def update(settings: dict, **new: object) -> dict:
    """
    Change some settings, and work out the ones that depend on them.

    Args:
        settings: Planner settings from read_settings.
        **new: The settings to change, like spec="ai".

    Returns:
        New settings. The old ones are not changed.
    """
    settings = {**settings, **new}
    return {**settings, "auto": list_required(settings["transcript"], settings["spec"],
                                              settings["requirements"]),
            # the planner looks at every course it gets, so only give it the ones that matter
            "courses": {c: CATALOG[c] for c in settings["requirements"] if c in CATALOG}}


def say_moves(old: dict, new: dict, course: str) -> str:
    """
    Say which other classes a change touched.

    Args:
        old: The finished state before the change.
        new: The finished state after the change.
        course: The class that was changed, which is left out.

    Returns:
        Like " CS350 moved too.", or "" if nothing else changed.
    """
    moves = [m for m in list_moves(old, new) if m["course"] != course]
    moved = [m["course"] for m in moves if m["to"]]
    lost = [m["course"] for m in moves if not m["to"] and m["course"] in new["requirements"]]
    words = f" {join_names(moved)} moved too." if moved else ""
    return words + (f" {join_names(lost)} can't fit without it." if lost else "")


def put_class(settings: dict, course: str, term: str) -> tuple[dict, str]:
    """
    Add a class, and any class it needs first.

    Args:
        settings: Planner settings from read_settings.
        course: Course to add, like "CS484".
        term: The best term for it, like "Fall 2029". Empty means any.

    Returns:
        The new settings, and what happened in one or two sentences.
    """
    if term in settings["past"]:
        return finish_class(settings, course, term)
    if course in settings["transcript"]:
        raise ValueError(f"You already finished {course}.")
    if course not in CATALOG:
        raise ValueError(f"I can't add {course}. It isn't open to CS students, or I don't know it.")
    old = solve(settings)
    if find_term(old["plan"], course):
        if not term:
            raise ValueError(f"{course} is already in your plan.")
        return move_class(settings, course, term)
    # one that didn't fit before gets another try
    clean = [c for c in settings["requirements"] if c != course]
    if clean != settings["requirements"]:
        old = solve(update(settings, requirements=clean))
    new = add_course(old, course, term)
    if new is None:
        raise ValueError(f"{course} doesn't fit in your plan.")
    settings = update(settings, requirements=new["requirements"], after=new["after"])
    new = solve(settings)
    place = find_term(new["plan"], course)
    also = [c for c in new["requirements"] if c not in old["requirements"] and c != course]
    words = f"{course} is in {place} now."
    if term and place != term:
        words = f"{course} can't go in {term}, so I put it in {place}."
    if also:
        words += f" I added {join_names(also)} too, since you need that first."
    return settings, words + say_moves(old, new, course)


def finish_class(settings: dict, course: str, term: str) -> tuple[dict, str]:
    """
    Save a class the student already took in a term that is over.

    Args:
        settings: Planner settings from read_settings.
        course: Course they took, like "AFM101".
        term: A key of settings["past"], like "Fall 2026".

    Returns:
        The new settings, and what happened in one or two sentences.
    """
    if course not in CATALOG and course not in settings["transcript"]:
        raise ValueError(f"I can't add {course}. It isn't open to CS students, or I don't know it.")
    if settings["past"][term] != "study":
        raise ValueError(f"You had no classes in {term}. It was {KINDS[settings['past'][term]]}.")
    if course in settings["transcript"] and settings["took"].get(course) == term:
        raise ValueError(f"{course} is already in {term}.")
    old = solve(settings)
    # with no grade given, guess the one they usually get
    new = redo_required(settings, {course: settings["exp_grade"], **settings["transcript"]},
                        {**settings["took"], course: term})
    return new, f"Got it, you took {course} in {term}.{say_moves(old, solve(new), course)}"


def unfinish_class(settings: dict, course: str) -> tuple[dict, str]:
    """
    Take out a class the student said they finished.

    Args:
        settings: Planner settings from read_settings.
        course: A finished course, like "PSYCH101".

    Returns:
        The new settings, and what happened in one or two sentences.
    """
    old = solve(settings)
    new = redo_required(settings, {c: g for c, g in settings["transcript"].items() if c != course},
                        {c: name for c, name in settings["took"].items() if c != course})
    state = solve(new)
    place = find_term(state["plan"], course)
    words = f"Okay, you haven't taken {course}."
    fits = f"so it's in {place} now" if place else "but it doesn't fit yet"
    if course in new["requirements"]:
        words += f" You need it, {fits}."
    return new, words + say_moves(old, state, course)


def redo_required(settings: dict, transcript: dict[str, int], took: dict[str, str]) -> dict:
    """
    Change the finished classes, and work out what they still must take.

    Args:
        settings: Planner settings from read_settings.
        transcript: Every finished course -> grade.
        took: Finished course -> the term they took it in.

    Returns:
        New settings, without the classes they don't need any more.
    """
    left = [c for c in settings["requirements"] if c not in transcript]
    new = update(settings, transcript=transcript, took=took, requirements=left)
    # finishing CS145 means they don't need CS135, and the other way around
    kept = [c for c in left if c in new["auto"] or c not in settings["auto"]]
    back = [c for c in new["auto"] if c not in settings["auto"] and c not in kept]
    return update(new, requirements=[*back, *kept],
                  after={c: name for c, name in settings["after"].items() if c in kept})


def move_class(settings: dict, course: str, term: str) -> tuple[dict, str]:
    """
    Move a planned class to another term.

    Args:
        settings: Planner settings from read_settings.
        course: Course to move, like "CS246".
        term: Term to put it in, like "Spring 2028".

    Returns:
        The new settings, and what happened in one or two sentences.
    """
    if term in settings["past"]:
        return finish_class(settings, course, term)
    if course in settings["transcript"]:
        raise ValueError(f"You already finished {course}. If you didn't, tell me to drop it first.")
    old = solve(settings)
    if find_term(old["plan"], course) is None:
        raise ValueError(f"{course} is not in your plan.")
    if find_term(old["plan"], course) == term:
        raise ValueError(f"{course} is already in {term}.")
    place = next((t for t in old["terms"] if t["name"] == term), None)
    if place is None:
        raise ValueError(f"{term or 'That'} is not one of your terms.")
    new = None if place["coop"] else try_move(old, course, term)
    if new is None:
        raise ValueError(f"{course} can't go in {term}. {why_not(old, course, place)}.")
    # plan again the same way a reload does, so both always show the same thing
    settings = update(settings, requirements=new["requirements"], after=new["after"])
    return settings, f"{course} is in {term} now.{say_moves(old, solve(settings), course)}"


def remove_class(settings: dict, course: str) -> tuple[dict, str]:
    """
    Take a class out of the plan.

    Args:
        settings: Planner settings from read_settings.
        course: Course to remove, like "CS349".

    Returns:
        The new settings, and what happened in one or two sentences.
    """
    if course in settings["transcript"]:
        return unfinish_class(settings, course)
    if course not in settings["requirements"]:
        raise ValueError(f"{course} is not in your plan.")
    old = solve(settings)
    settings = update(settings, requirements=[c for c in settings["requirements"] if c != course],
                      after={c: name for c, name in settings["after"].items() if c != course})
    words = f"{course} is gone."
    if course in settings["auto"]:
        words += LATER
    return settings, words + say_moves(old, solve(settings), course)


def add_required(settings: dict) -> tuple[dict, str]:
    """
    Put back every class they must take.

    Args:
        settings: Planner settings from read_settings.

    Returns:
        The new settings, and what happened in one sentence.
    """
    back = [c for c in settings["auto"] if c not in settings["requirements"]]
    settings = update(settings, requirements=[*back, *settings["requirements"]])
    return settings, "All the required classes are back."


def switch_term(settings: dict, name: str, kind: str) -> tuple[dict, str]:
    """
    Make a term a study term, a co-op term, or time off.

    Args:
        settings: Planner settings from read_settings.
        name: The term, like "Spring 2028".
        kind: "study", "coop" or "off".

    Returns:
        The new settings, and what happened in one or two sentences.
    """
    old = solve(settings)
    # the plan may have grown terms that aren't in the settings yet
    known = {t["name"]: t for t in old["terms"]
             if t in settings["terms"] or when(t["name"]) <= when(name)}
    if name not in known and name not in settings["off"]:
        raise ValueError(f"{name} is not one of your terms.")
    known.pop(name, None)
    if kind != "off":
        known[name] = {"name": name, "season": name[0], "coop": kind == "coop"}
    if not known:
        raise ValueError("You need at least one term.")
    off = [n for n in settings["off"] if n != name] + ([name] if kind == "off" else [])
    settings = update(settings, terms=sorted(known.values(), key=lambda t: when(t["name"])), off=off)
    return settings, f"{name} is {KINDS[kind]} now.{say_moves(old, solve(settings), '')}"


def switch_spec(settings: dict, spec: str) -> tuple[dict, str]:
    """
    Change the specialization, and the classes it makes them take.

    Args:
        settings: Planner settings from read_settings.
        spec: A key of SPECIALIZATIONS, like "ai". Empty means none.

    Returns:
        The new settings, and what happened in one or two sentences.
    """
    if spec and spec not in SPECIALIZATIONS:
        raise ValueError("That is not a specialization for CS.")
    old = solve(settings)
    must = list_required(settings["transcript"], spec, settings["requirements"])
    kept = [c for c in settings["requirements"] if c not in settings["auto"] and c not in must]
    settings = update(settings, spec=spec, requirements=[*must, *kept])
    name = SPECIALIZATIONS[spec]["name"] if spec else ""
    words = f"Your specialization is {name} now." if spec else "You have no specialization now."
    return settings, words + say_moves(old, solve(settings), "")


def switch_year(settings: dict, year: int) -> tuple[dict, str]:
    """
    Lay out every term again for another graduation year.

    Args:
        settings: Planner settings from read_settings.
        year: The year they want to graduate, like 2030.

    Returns:
        The new settings, and what happened in one or two sentences.
    """
    first = min([*[t["name"] for t in settings["terms"]], *settings["off"]], key=when)
    start = when(first) // 3
    if not start <= year <= start + MAX_YEARS:
        raise ValueError(f"Pick a year from {start} to {start + MAX_YEARS}.")
    fresh = update(settings, after={}, off=[], year=year)
    plan = lay_out(fresh, first, year, any(t["coop"] for t in settings["terms"]))
    settings = use_layout(fresh, plan)
    end = next(t["name"] for t in reversed(solve(settings)["terms"]))
    if when(end) // 3 > year:
        return settings, f"{year} is too soon. The earliest I can find is {end}."
    return settings, f"You finish in {end} now."


def switch_sequence(settings: dict, sequence: str) -> tuple[dict, str]:
    """
    Lay out every term again to follow a co-op sequence.

    Args:
        settings: Planner settings from read_settings.
        sequence: A key of SEQUENCES, like "2".

    Returns:
        The new settings, and what happened in one or two sentences.
    """
    if sequence not in SEQUENCES:
        raise ValueError("Which co-op sequence, 1, 2, 3 or 4?")
    first = min([*[t["name"] for t in settings["terms"]], *settings["off"]], key=when)
    fresh = update(settings, after={}, off=[], sequence=sequence)
    year = settings.get("year") or max(when(t["name"]) for t in settings["terms"]) // 3
    settings = use_layout(fresh, lay_out(fresh, first, year, True))
    end = solve(settings)["terms"][-1]["name"]
    return settings, f"You're on Sequence {sequence} now, and you finish in {end}."


def use_layout(settings: dict, plan: dict) -> dict:
    """
    Put the terms from lay_out into the settings.

    Args:
        settings: Planner settings from read_settings.
        plan: From lay_out.

    Returns:
        The new settings.
    """
    terms = [{"name": t["name"], "season": t["season"], "coop": t["kind"] == "coop"}
             for t in plan["terms"] if t["kind"] != "off"]
    return update(settings, terms=terms, load=plan["load"],
                  off=[t["name"] for t in plan["terms"] if t["kind"] == "off"])


def switch_level(settings: dict, course: str, harder: bool) -> tuple[dict, str]:
    """
    Trade a required class for its advanced version, or back.

    Args:
        settings: Planner settings from read_settings.
        course: Either version, like "CS240" or "CS240E".
        harder: True for the advanced version, False for the normal one.

    Returns:
        The new settings, and what happened in one or two sentences.
    """
    pairs = list_advanced()
    normal = next((n for n, adv in pairs.items() if course in (n, adv)), None)
    if normal is None:
        raise ValueError(f"{course} doesn't have an advanced version you can use here.")
    before, new = (normal, pairs[normal]) if harder else (pairs[normal], normal)
    if new in settings["requirements"]:
        raise ValueError(f"{new} is already in your plan.")
    if before not in settings["requirements"]:
        raise ValueError(f"{before} is not in your plan, so I can't trade it.")
    old = solve(settings)
    wants = [new if c == before else c for c in settings["requirements"]]
    after = {c: name for c, name in settings["after"].items() if c != before}
    for tries in (after, {}):
        trial = update(settings, requirements=wants, after=tries)
        state = solve(trial)
        if find_term(state["plan"], new) and len(state["missing"]) <= len(old["missing"]):
            place = find_term(state["plan"], new)
            words = f"{new} is in {place} now, instead of {before}."
            return trial, words + say_moves(old, state, before).replace(f"{new} ", "", 1)
    needs = prereqs_to_text(CATALOG[new]["prereqs"])
    words = f"I can't fit {new}. It needs {needs or 'a term where it runs'}."
    if "%" in needs:
        words += (f" I'm guessing {settings['exp_grade']}% for classes you haven't taken yet."
                  " If you usually do better, tell me your average.")
    raise ValueError(words)


def switch_grade(settings: dict, grade: str) -> tuple[dict, str]:
    """
    Change the grade the planner guesses for classes they haven't taken.

    Args:
        settings: Planner settings from read_settings.
        grade: A whole number from 0 to 100, like "85".

    Returns:
        The new settings, and what happened in one or two sentences.
    """
    if not grade.isdigit() or int(grade) > 100:
        raise ValueError("What average do you expect, from 0 to 100?")
    old = solve(settings)
    settings = update(settings, exp_grade=int(grade))
    return settings, f"I'll plan with {grade}% from now on.{say_moves(old, solve(settings), '')}"


def make_change(settings: dict, change: dict) -> tuple[dict, str]:
    """
    Do one change the AI read from the student's message.

    Args:
        settings: Planner settings from read_settings.
        change: Like {"do": "move", "course": "CS341", "term": "Fall 2028",
            "value": None}. value is a specialization, a year, a
            sequence or a grade.

    Returns:
        The new settings, and what happened in one or two sentences.
    """
    do = change["do"]
    course = re.sub(r"\W", "", change["course"] or "").upper()
    term = " ".join((change["term"] or "").split()).title()
    value = str(change["value"] or "").strip()
    if do in ("add", "remove", "move", "advanced", "normal") and not course:
        raise ValueError("Which class? Tell me its code, like CS348.")
    if do in ("move", *KINDS) and not re.fullmatch(r"(Winter|Spring|Fall) \d{4}", term):
        raise ValueError("Which term? Tell me, like Fall 2028 or 2A.")
    if do == "add":
        return put_class(settings, course, term)
    if do == "remove":
        return remove_class(settings, course)
    if do == "move":
        return move_class(settings, course, term)
    if do == "spec":
        return switch_spec(settings, "" if value.lower() == "none" else value.lower())
    if do in ("advanced", "normal"):
        return switch_level(settings, course, do == "advanced")
    if do == "sequence":
        return switch_sequence(settings, value)
    if do == "grade":
        return switch_grade(settings, value.rstrip("%"))
    if do == "year":
        if not value.isdigit():
            raise ValueError("Which year do you want to graduate?")
        return switch_year(settings, int(value))
    return switch_term(settings, term, do)

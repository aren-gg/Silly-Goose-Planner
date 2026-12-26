"""
The 2026 graduation rules for the Bachelor of Computer Science (BCS).

Course rules come from two files:
    backend/courses.json     the required courses
    backend/electives.json   every other course a CS student can take

The specializations are in specializations.py.

The rules were read from the official 2026-2027 calendar and the CS checklist:
https://uwaterloo.ca/academic-calendar/undergraduate-studies/catalog#/programs/SJPJkCAih
https://uwaterloo.ca/computer-science/sites/default/files/uploads/documents/2026-present-bcs-final1.pdf
"""
import json
import math
import re
from functools import cache
from pathlib import Path

from specializations import get_group

ELECTIVES = json.loads((Path(__file__).parent / "electives.json").read_text())
COURSES = json.loads((Path(__file__).parent / "courses.json").read_text())

DEGREE_UNITS = 20.0   # a normal course is 0.5 units
TERM_UNITS = 2.75     # the most you can take in a term without special permission
TERM_COURSES = 5      # the normal load
FULL_TIME = 3         # the fewest classes for a full-time student

# One course from every row. The first one is the usual choice.
REQUIRED = [
    ["CS135", "CS145", "CS115"], ["MATH135", "MATH145"], ["MATH137", "MATH147", "MATH127"],
    ["CS136", "CS146"], ["CS136L"], ["MATH136", "MATH146"], ["MATH138", "MATH148", "MATH128"],
    ["CS246", "CS246E"], ["CS245", "CS245E"], ["STAT230", "STAT240"], ["CS241", "CS241E"],
    ["CS251", "CS251E"], ["MATH239", "MATH249"], ["CS240", "CS240E"], ["STAT231", "STAT241"],
    ["CS341"], ["CS350"],
]
CORE = {course for row in REQUIRED for course in row}

COMM_1 = {"COMMST100", "COMMST223", "EMLS101", "EMLS102", "EMLS129", "ENGL109", "ENGL119",
          "ENGL129", "EMLS101R", "EMLS102R", "EMLS129R"}
COMM_2 = {"COMMST225", "COMMST227", "COMMST228", "EMLS103", "EMLS104", "EMLS110", "ENGL101B",
          "ENGL108B", "ENGL108D", "ENGL208B", "ENGL209", "ENGL210E", "ENGL210F", "ENGL378",
          "EMLS103R", "EMLS104R", "EMLS110R"}

# The spots a student fills with their own picks: id, name, units needed.
PARTS = [
    ("comm1", "First communication class", 0.5),
    ("comm2", "Second communication class", 0.5),
    ("cs1", "CS 440 to 498, or CO 487 or STAT 440", 0.5),
    ("cs2", "CS 440 to 489", 1.0),
    ("cs3", "CS 340 to 398, or CS 440 to 489", 1.5),
    ("arts", "Arts and business", 1.0),
    ("science", "Science, health and environment", 1.0),
    ("either", "More arts or science", 2.0),
    ("free", "Anything you like", 3.75),
]
DEEP_UNITS = 1.0  # of the arts and science picks, this much must be 200-level or higher


@cache
def get_units(course: str) -> float:
    """
    Get how many units a course is worth.

    Args:
        course: Course code, like "CS136L".

    Returns:
        The units, like 0.25. Most courses are 0.5.
    """
    return 0.25 if course == "CS136L" else ELECTIVES.get(course, {}).get("units", 0.5)


@cache
def get_level(course: str) -> int:
    """
    Get a course's number without its letters.

    Args:
        course: Course code, like "CS136L".

    Returns:
        The number, like 136. 0 if it has none.
    """
    found = re.search(r"\d+", course)
    return int(found[0]) if found else 0


def get_required(spec: str) -> list[list[str]]:
    """
    Get the required courses for a student's specialization.

    Args:
        spec: The specialization, like "ai". Empty means none.

    Returns:
        REQUIRED, but Digital Hardware takes ECE222 in place of CS251.
    """
    if spec != "hardware":
        return REQUIRED
    return [["ECE222"] if "CS251" in row else row for row in REQUIRED]


@cache
def is_advanced(course: str) -> bool:
    """
    Check if a course is the harder version of another one.

    Args:
        course: Course code, like "CS240E".

    Returns:
        True if its name says Advanced Level or Enriched.
    """
    name = (COURSES.get(course) or ELECTIVES.get(course) or {"name": ""})["name"]
    return "(Advanced Level)" in name or "(Enriched)" in name


def list_advanced() -> dict[str, str]:
    """
    Match each required class to its harder version.

    Returns:
        Course -> harder course, like {"CS240": "CS240E", "MATH136": "MATH146"}.
    """
    return {row[0]: course for row in REQUIRED for course in row[1:] if is_advanced(course)}


@cache
def needs_level(course: str) -> int:
    """
    Find the earliest level a course can be taken in.

    Args:
        course: Course code, like "CO487".

    Returns:
        0 for 1A, 1 for 1B, 2 for 2A, and so on. 0 also means any.
    """
    level = ELECTIVES.get(course, {}).get("level")
    return (int(level[0]) - 1) * 2 + "AB".index(level[1]) if level else 0


@cache
def counts_for(course: str, part: str) -> bool:
    """
    Check if a course can fill one kind of spot.

    Args:
        course: Course code, like "PSYCH101".
        part: An id from PARTS, or a group id like "ai:1". "deep", "arts2"
            and "science2" are the same as "either", "arts" and "science",
            but at the 200-level or higher.

    Returns:
        True if it can. Required courses never count for a spot.
    """
    if ":" in part:
        return course in get_group(part)["courses"]
    if course in CORE:
        return False
    number = get_level(course)
    is_cs = re.match(r"CS\d", course) is not None
    area = ELECTIVES.get(course, {}).get("area")
    if part == "comm1":
        return course in COMM_1
    if part == "comm2":
        return course in COMM_1 or course in COMM_2
    if part == "cs1":
        return is_cs and 440 <= number <= 498 or course in ("CS499T", "CO487", "STAT440")
    if part == "cs2":
        return is_cs and 440 <= number <= 489
    if part == "cs3":
        return is_cs and (340 <= number <= 398 or 440 <= number <= 489)
    if part in ("arts", "science"):
        return area == part
    if part == "either":
        return area in ("arts", "science")
    if part == "deep":
        return area in ("arts", "science") and number >= 200
    if part in ("arts2", "science2"):
        return area == part[:-1] and number >= 200
    return True


def check_degree(have: list[str], spec: str = "") -> dict:
    """
    Check a list of courses against the graduation rules.

    Every course is used for one spot only.

    Args:
        have: Every course finished or planned, like ["CS135", "ENGL109"].
        spec: The specialization, like "hardware". Empty means none.

    Returns:
        "required": rows of REQUIRED with nothing taken, like [["CS341"]]
        "parts": one dict per part, with its id, name, need (units),
            courses, and open (how many more courses it takes)
        "deep": units of 200-level or higher arts and science picks
        "units": units in total
        "done": True if every rule is met
    """
    have = list(dict.fromkeys(have))
    rows = get_required(spec)
    required = [row for row in rows if not any(c in have for c in row)]
    used = {next(c for c in row if c in have) for row in rows if row not in required}
    # a second course from the same required row is only extra credit
    left = [c for c in have if c not in used]

    parts = []
    for part, name, need in PARTS:
        fits = [c for c in left if counts_for(c, part) or part == "free"]
        if part == "comm1" or part == "comm2":
            fits.sort(key=get_level)  # keep the higher ones for the 200-level rule
        elif part in ("arts", "science", "either"):
            fits.sort(key=lambda c: get_level(c) < 200)
        elif part == "cs1":
            fits.sort(key=lambda c: counts_for(c, "cs2"))  # use the ones only it can take
        picks, total = [], 0.0
        for course in fits:
            if part == "free" or total < need:
                picks.append(course)
                total += get_units(course)
        left = [c for c in left if c not in picks]
        parts.append({"id": part, "name": name, "need": need, "courses": picks,
                      "open": max(0, math.ceil((need - total) / 0.5))})

    breadth = [c for p in parts if p["id"] in ("arts", "science", "either") for c in p["courses"]]
    deep = sum(get_units(c) for c in breadth if get_level(c) >= 200)
    units = sum(get_units(c) for c in have)
    done = (not required and not any(p["open"] for p in parts)
            and deep >= DEEP_UNITS and units >= DEGREE_UNITS)
    return {"required": required, "parts": parts, "deep": deep, "units": units, "done": done}


def split_deep(degree: dict) -> None:
    """
    Mark which open arts and science spots must be 200-level or higher.

    Changes "left" of each part. The marked spots become new parts:
    "deep", "arts2" and "science2". With no arts or science spots left, a
    free spot is marked, or one more class is added.

    Args:
        degree: From share_spots.
    """
    left = degree["left"]
    short = math.ceil(max(0, DEEP_UNITS - degree["deep"]) / 0.5)
    for part, deep in (("either", "deep"), ("arts", "arts2"), ("science", "science2")):
        left[deep] = min(short, left[part])
        left[part] -= left[deep]
        short -= left[deep]
    left["deep"] += short
    left["free"] -= min(short, left["free"])


def share_spots(degree: dict, special: dict | None) -> list[str]:
    """
    Let the specialization's open spots fill degree spots too.

    One course can count for both, like CS486 for AI and for "CS 440 to 489".
    Adds "left" to degree, how many spots of each part are still open after
    the specialization takes its share.

    Args:
        degree: From check_degree.
        special: From check_specialization, or None.

    Returns:
        A group id for every open spot of the specialization, like
            ["ai:1", "ai:3", "ai:3"]
    """
    left = {p["id"]: p["open"] for p in degree["parts"]}
    degree["left"] = left
    spots = []
    for group in special["groups"] if special else []:
        spec = group["id"].split(":")[0]
        options = [c for c in group["options"] if c in ELECTIVES and is_open(c, spec)]
        # only use a part that every choice counts for, so any pick works
        parts = [p for p in left if all(counts_for(c, p) for c in options)]
        spots += [(len(parts), group["id"], parts)] * group["open"]

    # the ones that fit the fewest parts choose first
    for _, _, parts in sorted(spots, key=lambda s: s[0]):
        part = next((p for p in parts if left[p]), None)
        if part:
            left[part] -= 1
    split_deep(degree)
    return [group for _, group, _ in spots]


@cache
def is_open(course: str, spec: str) -> bool:
    """
    Check if a course is open to a student with this specialization.

    Args:
        course: Course code, like "ECE222".
        spec: The specialization, like "hardware". Empty means none.

    Returns:
        False if only another specialization can take it.
    """
    return ELECTIVES.get(course, {}).get("only", spec) == spec


def even_out(slots: dict[str, list[str]], plan: dict[str, list[str]]) -> None:
    """
    Move easy spots later until the last term has a full-time load.

    Changes slots.

    Args:
        slots: Term name -> part ids, from place_slots.
        plan: Term name -> courses, from undergrad_plan.
    """
    used = [name for name in slots if slots[name] or plan[name] not in ([], ["co-op"])]
    for name in reversed(used[:-1]):
        easy = [part for part in slots[name] if part in ("arts", "science", "either", "free", "deep")]
        last = len(slots[used[-1]]) + len(plan[used[-1]])
        if easy and last < FULL_TIME < len(slots[name]) + len(plan[name]):
            slots[name].remove(easy[-1])
            slots[used[-1]].append(easy[-1])


def count_ready(part: str, taken: set[str], season: str, level: int) -> int:
    """
    Count the courses that could fill a spot in one term.

    Args:
        part: An id from PARTS, or a group id like "ai:1".
        taken: Every course that could be finished before the term.
        season: "F", "W" or "S".
        level: The student's level that term, like 2 for 2A.

    Returns:
        How many courses run that season and have their prerequisites met.
    """
    ready = 0
    for course, info in ELECTIVES.items():
        if (season in info["terms"] and course not in taken and counts_for(course, part)
                and needs_level(course) <= level and is_open(course, part.split(":")[0])
                and all(taken & set(group) for group in info["prereqs"])
                and (not info.get("coreqs") or taken & set(info["coreqs"]))):
            ready += 1
    return ready


def place_slots(state: dict, degree: dict, special: dict | None) -> tuple[dict[str, list[str]], int]:
    """
    Spread the spots still to pick over the terms that have room.

    Args:
        state: Planner settings and the plan. "closed" is an optional
            term name that gets no spots.
        degree: From check_degree.
        special: From check_specialization, or None.

    Returns:
        Term name -> part ids, like {"Winter 2027": ["comm1", "ai:1"]},
        and how many spots had no room.
    """
    mine = share_spots(degree, special)
    left = degree["left"]
    cs = [part for part in ("cs3", "cs2", "cs1") for _ in range(left[part])]
    first = [part for part in ("comm1", "comm2") for _ in range(left[part])]
    other = []
    # take turns, so no term is all arts
    kinds = ("arts", "science", "either", "free", "deep", "arts2", "science2")
    for i in range(max(left[k] for k in kinds)):
        other += [k for k in kinds if i < left[k]]
    waiting = first + mine + cs + other

    slots, room = {}, {}
    taken = set(state["transcript"])
    level = round(sum(get_units(c) for c in taken) / (TERM_COURSES * 0.5))
    for term in state["terms"]:
        name = term["name"]
        slots[name] = []
        if term["coop"]:
            continue
        planned = state["plan"][name]
        room[name] = max(0, state["load"] - sum(get_units(c) > 0.25 for c in planned))
        if name == state.get("closed"):
            room[name] = 0
        cs_here = sum(c.startswith("CS") for c in planned)
        ready = {}
        for part in list(waiting):
            if not room[name]:
                break
            if part in cs or part in mine:
                if part not in ready:
                    ready[part] = count_ready(part, taken, term["season"], level)
                is_cs = part in cs or all(c.startswith("CS") for c in get_group(part)["courses"])
                if ready[part] <= slots[name].count(part) or is_cs and cs_here >= 3:
                    continue
                cs_here += is_cs
            waiting.remove(part)
            slots[name].append(part)
            room[name] -= 1
        taken.update(planned)
        level += 1
        # an earlier pick can be what a later one needs, like FINE100 for FINE228
        for part in slots[name]:
            if part in mine:
                taken.update(get_group(part)["courses"])

    # what never had a good term goes where there is room, latest first
    for name in reversed(room):
        while waiting and room[name] > 0:
            slots[name].append(waiting.pop())
            room[name] -= 1
    if "closed" not in state:
        even_out(slots, state["plan"])
    return slots, len(waiting)

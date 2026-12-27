"""
The part of the degree a student has already done.

They only tell the planner which classes they finished and which school term
is next. This guesses when each term was and which classes were in it. The
student can fix any wrong guess on the page.
"""
from full_plan import CATALOG, list_terms, when
from graduation import REQUIRED, TERM_COURSES, get_level, get_units
from sequences import LEVELS, SEQUENCES, get_kind, get_labels, starts_at

# The term most students take each required course in. From the CS suggested sequence:
# https://uwaterloo.ca/computer-science/sites/default/files/uploads/documents/scs-2022-2023-bcs.pdf
USUAL = {
    "1A": ["CS135", "MATH135", "MATH137"],
    "1B": ["CS136", "CS136L", "MATH136", "MATH138"],
    "2A": ["CS245", "CS246", "STAT230"],
    "2B": ["CS240", "CS241", "CS251", "MATH239"],
    "3A": ["CS341", "STAT231"],
    "3B": ["CS350"],
}


def guess_level(transcript: dict[str, int]) -> str:
    """
    Guess which school term is next from the classes a student finished.

    Args:
        transcript: Course -> grade, for courses already taken.

    Returns:
        A name from LEVELS, like "2B".
    """
    units = sum(get_units(c) for c in transcript)
    return LEVELS[min(len(LEVELS) - 1, round(units / (TERM_COURSES * 0.5)))]


def guess_past(first: str, level: str, coop: bool, sequence: str) -> dict[str, str]:
    """
    Guess what each term before now was for.

    Args:
        first: The next term, like "Winter 2027".
        level: The next school term, like "2B".
        coop: True if the student is in co-op.
        sequence: A key of SEQUENCES. Empty means they aren't sure.

    Returns:
        Term name -> "study", "coop" or "off", from 1A until now. Empty if
        they haven't started.
    """
    done = LEVELS.index(level)
    if not done:
        return {}
    year = when(first) // 3
    for key in ([sequence] if sequence else SEQUENCES) if coop else []:
        for end in range(year, year + 6):
            labels = get_labels(key, end)
            if starts_at(labels, first) == level:
                return {name: get_kind(label) for name, label in labels.items() if when(name) < when(first)}

    # no chart matches, so say they went to school every fall and winter
    start = year
    while True:
        names = [name for name in list_terms(f"Fall {start}", first) if name != first]
        school = [name for name in names if not name.startswith("Spring")][:done]
        if len(school) == done:
            break
        start -= 1
    spare = "coop" if coop else "off"
    return {name: "study" if name in school else spare if i > 1 else "off"
            for i, name in enumerate(names)}


def place_past(settings: dict) -> dict[str, list[str]]:
    """
    Put every finished class in the term it was most likely taken.

    The student's own answer comes first, then the usual term for a required
    class. Everything else goes in the emptiest term where it runs.

    Args:
        settings: Planner settings from read_settings. Needs transcript,
            past and took.

    Returns:
        Term name -> courses, for each past school term.
    """
    terms = [name for name, kind in settings["past"].items() if kind == "study"]
    placed = {name: [] for name in terms}
    if not terms:
        return placed
    # a harder version, like CS145, goes where the normal one would
    normal = {course: row[0] for row in REQUIRED for course in row}
    usual = {course: name for level, name in zip(LEVELS, terms) for course in USUAL.get(level, [])}
    left = []
    for course in settings["transcript"]:
        name = settings["took"].get(course)
        name = name if name in placed else usual.get(normal.get(course))
        if name:
            placed[name].append(course)
        else:
            left.append(course)
    for course in sorted(left, key=get_level):
        info = CATALOG.get(course, {"terms": ["F", "W", "S"], "prereqs": []})
        before, fits = set(), []
        for name in terms:
            if name[0] in info["terms"] and all(before & set(group) for group in info["prereqs"]):
                fits.append(name)
            before |= set(placed[name])
        placed[min(fits or terms[-1:], key=lambda name: len(placed[name]))].append(course)
    return placed


def label_all(past: dict[str, str], terms: list[dict], level: str) -> dict[str, str]:
    """
    Name every term from 1A to graduation.

    Args:
        past: Term name -> kind, from guess_past.
        terms: The planned terms, same format as in undergrad_plan.
        level: The next school term, like "2B".

    Returns:
        Term name -> label, like {"Fall 2026": "1A", "Spring 2027": "WT1"}.
        Extra school terms and terms off have no label.
    """
    labels = {}
    school, works = 0, 0
    kinds = [*past.items(), *((t["name"], "coop" if t["coop"] else "study") for t in terms)]
    for i, (name, kind) in enumerate(kinds):
        if i == len(past):
            school = LEVELS.index(level)
        if kind == "coop":
            works += 1
            labels[name] = f"WT{works}"
        elif kind == "study":
            # past terms can't go beyond the one that's next
            last = LEVELS.index(level) if i < len(past) else len(LEVELS)
            if school < last:
                labels[name] = LEVELS[school]
            school += 1
    return labels

"""
The official 2026 specializations a Computer Science student can add.

The rules are in specializations.json. Each one has groups, like
"complete 1 of CS480 or CS485", and one_of, the sets of courses where only
one can count.
"""
import json
from pathlib import Path

SPECIALIZATIONS = json.loads((Path(__file__).parent / "specializations.json").read_text())


def get_group(part: str) -> dict:
    """
    Find one group of a specialization.

    Args:
        part: A group id, like "ai:1" for the second group of "ai".

    Returns:
        The group, like
            {"name": "Machine learning", "need": 1, "courses": ["CS480", "CS485"]}
    """
    spec, number = part.split(":")
    return SPECIALIZATIONS[spec]["groups"][int(number)]


def check_specialization(spec: str, have: list[str]) -> dict | None:
    """
    Check a list of courses against one specialization.

    Every course is used for one group only. Groups are filled in order,
    so in the json a group with fewer choices comes first.

    Args:
        spec: A key of SPECIALIZATIONS, like "ai". Empty means none.
        have: Every course finished or planned, like ["CS486", "CS480"].

    Returns:
        None if spec is empty. If not, a dict with:
        "name", "link" and "note": from specializations.json
        "groups": one dict per group, with its id, name, short, need,
            courses (the ones used), options (the ones that would still
            count), and open (how many more it takes)
        "done": True if every group is full
    """
    if not spec:
        return None
    rules = SPECIALIZATIONS[spec]

    # courses that can't count, because another from the same set does
    blocked = set()
    for same in rules["one_of"]:
        taken = [c for c in same if c in have]
        if taken:
            blocked.update(c for c in same if c != taken[0])

    used = set()
    groups = []
    for i, group in enumerate(rules["groups"]):
        picks = [c for c in group["courses"] if c in have and c not in used | blocked]
        picks = picks[:group["need"]]
        used.update(picks)
        groups.append({"id": f"{spec}:{i}", "name": group["name"], "short": rules["short"],
                       "need": group["need"], "courses": picks,
                       "options": [c for c in group["courses"] if c not in have and c not in blocked],
                       "open": group["need"] - len(picks)})
    return {"name": rules["name"], "link": rules["link"], "note": rules.get("note", ""),
            "groups": groups, "done": not any(g["open"] for g in groups)}

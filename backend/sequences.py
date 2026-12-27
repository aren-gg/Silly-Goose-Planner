"""
The official co-op sequences for Computer Science.

A sequence says which terms are for school and which are for work, from the
fall of first year to graduation. The charts are in sequences.json.
"""
import json
from pathlib import Path

DATA = json.loads((Path(__file__).parent / "sequences.json").read_text())
SEQUENCES = DATA["sequences"]
YEARS = 5  # every sequence ends in the fifth year after it starts
SEASONS = ("Fall", "Winter", "Spring")
LEVELS = ("1A", "1B", "2A", "2B", "3A", "3B", "4A", "4B")


def get_labels(sequence: str, year: int) -> dict[str, str]:
    """
    Match a sequence to real terms.

    Args:
        sequence: A key of SEQUENCES, like "1". Empty means none.
        year: The year the sequence ends, like 2031.

    Returns:
        Term name -> what it is, like {"Fall 2026": "1A", "Spring 2027": "WT1"}.
        Empty if there is no sequence.
    """
    if not sequence:
        return {}
    start = year - YEARS
    return {f"{SEASONS[i % 3]} {start + (i + 2) // 3}": label
            for i, label in enumerate(SEQUENCES[sequence]["terms"])}


def starts_at(labels: dict[str, str], first: str) -> str:
    """
    Find the next school term in a sequence.

    Args:
        labels: Term name -> label, from get_labels.
        first: The next term, like "Winter 2027".

    Returns:
        The first school term from then on, like "2B". Empty if there is none
        or the sequence hasn't started.
    """
    names = list(labels)
    if first not in names:
        return ""
    later = [labels[name] for name in names[names.index(first):]]
    return next((label for label in later if get_kind(label) == "study"), "")


def get_kind(label: str) -> str:
    """
    Turn a label from a chart into the kind of term it is.

    Args:
        label: Like "2A", "WT1" or "Off".

    Returns:
        "study", "coop" or "off".
    """
    return "off" if label == "Off" else "coop" if label.startswith("WT") else "study"

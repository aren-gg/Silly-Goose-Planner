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


def label_terms(sequence: str, kinds: dict[str, str]) -> dict[str, str]:
    """
    Name the terms of a plan with the chart that matches it best.

    Args:
        sequence: A key of SEQUENCES, like "1". Empty means none.
        kinds: Term name -> "study", "coop" or "off".

    Returns:
        Term name -> label, like {"Winter 2027": "1B"}. A term the student
        changed has no label.
    """
    best = {}
    years = [int(name.split()[1]) for name in kinds]
    for year in range(min(years), min(years) + YEARS + 2):
        labels = get_labels(sequence, year)
        same = {name: labels[name] for name in kinds
                if name in labels and get_kind(labels[name]) == kinds[name]}
        best = max(best, same, key=len)
    return best


def get_kind(label: str) -> str:
    """
    Turn a label from a chart into the kind of term it is.

    Args:
        label: Like "2A", "WT1" or "Off".

    Returns:
        "study", "coop" or "off".
    """
    return "off" if label == "Off" else "coop" if label.startswith("WT") else "study"

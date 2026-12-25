import json
from rules import c_avail

def term_options(stu_tscpt: dict[str, int], courses: dict, season: str) -> list[str]:
    """Returns a list of available courses to take for a specified season."""
    t_list = []
    for course in c_avail(stu_tscpt, courses):
        if season in courses[course]["terms"]:
            t_list.append(course)
    return t_list


def term_picks(t_options: list[str], requirements: list[str], c_max: int) -> list[str]:
    """Returns a list of required courses to take this term, up till c_max."""
    t_list = []
    for course in requirements:
        if course in t_options and len(t_list) < c_max:
            t_list.append(course)
    return t_list


def coreqs_met(course: str,
                     t_picks: list[str],
                     stu_tscpt: dict[str, int],
                     courses: dict) -> bool:
    """Returns True if course has no corequisite, or if one is/was taken in current/prior term/s."""
    coreqs = courses[course].get("coreqs", [])
    if len(coreqs) == 0:
        return True
    else:
        for coreq in coreqs:
            if coreq in t_picks or coreq in stu_tscpt:
                return True
        return False



def undergrad_plan(stu_tscpt: dict[str, int], 
                   courses: dict, 
                   requirements: list[str], 
                   terms: list[dict], 
                   c_max: int, 
                   exp_grade: int) -> dict:
    """
    Return a term by term plan of the required courses.

    Skips co-op terms. Assumes the student passes every planned
    course with exp_grade.
    
    Args:
        stu_tscpt: Course -> grade, for courses already taken.
        courses: Course info from courses.json.
        requirements: Courses to plan, most important first.
        terms: Terms in order, each with a name, season and coop.
        c_max: Max courses per term.
        exp_grade: Grade assumed for planned 
        
    Returns:
        Each term's name and its list of courses, or ["co-op"].
    """
    t_tscpt = dict(stu_tscpt)
    t_plan = {}
    for term in terms:
        if term["coop"]:
            t_plan[term["name"]] = ["co-op"]
        else:
            t_options = term_options(t_tscpt, courses, term["season"])
            t_picks = term_picks(t_options, requirements, c_max)
            t_plan[term["name"]] = []
            for t_pick in t_picks:
                if coreqs_met(t_pick, t_picks, t_tscpt, courses):
                    t_plan[term["name"]].append(t_pick)
            for course in t_plan[term["name"]]:
                t_tscpt[course] = exp_grade
    return t_plan







def main():
    with open("courses.json") as file:
        courses = json.load(file)

if __name__ == "__main__":
    main()

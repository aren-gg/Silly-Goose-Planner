import json
from rules import c_avail, has_antireq, is_student_eligible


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
                if (coreqs_met(t_pick, t_picks, t_tscpt, courses) and not 
                    has_antireq(t_plan[term["name"]], courses[t_pick])):
                    t_plan[term["name"]].append(t_pick)
            for course in t_plan[term["name"]]:
                t_tscpt[course] = exp_grade
    return t_plan


def could_not_place(plan: dict[str, list[str]], requirements: list[str]) -> list[str]:
    """Returns a list of required courses that did not fit in any term."""
    t_missing = []
    for requirement in requirements:
        found = False
        for term in plan:
            if requirement in plan[term]:
                found = True
        if not found:
            t_missing.append(requirement)
    return t_missing


def check_plan(plan: dict[str, list[str]],
               stu_tscpt: dict[str, int],
               courses: dict,
               terms: list[dict],
               exp_grade: int) -> list[str]:
    """
    Check a finished plan for broken rules.

    Checks terms offered, prerequisites, minimum grades,
    corequisites and antirequisites.

    Args:
        plan: Term name -> courses, from undergrad_plan.
        stu_tscpt: Course -> grade, for courses already taken.
        courses: Course info from courses.json.
        terms: Terms in order, each with a name, season and coop.
        exp_grade: Grade assumed for planned courses.

    Returns:
        One message per broken rule. Empty means none were found.
    """
    t_tscpt = dict(stu_tscpt)
    problems = []
    for term in terms:
        if not term["coop"]:
            name = term["name"]
            for course in plan[name]:
                info = courses[course]

                if term["season"] not in info["terms"]:
                    problems.append(f"{name}: {course} does not run this term")

                if not is_student_eligible(t_tscpt, info):
                    problems.append(f"{name}: {course} rules not met")

                if not coreqs_met(course, plan[name], t_tscpt, courses):
                    problems.append(f"{name}: {course} is missing its coreq")
                    
                if has_antireq(plan[name], info):
                    problems.append(f"{name}: {course} has an antireq this term")
                

            for course in plan[name]:
                t_tscpt[course] = exp_grade
    return problems
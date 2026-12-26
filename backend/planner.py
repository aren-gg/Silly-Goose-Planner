from rules import c_avail, has_antireq, is_student_eligible


def term_options(stu_tscpt: dict[str, int], courses: dict, season: str) -> list[str]:
    """
    List the courses a student could take in a season.

    Args:
        stu_tscpt: Course -> grade, for courses already taken.
        courses: Course info from courses.json.
        season: "F", "W" or "S".

    Returns:
        Eligible courses that run in that season.
    """
    t_list = []
    for course in c_avail(stu_tscpt, courses):
        if season in courses[course]["terms"]:
            t_list.append(course)
    return t_list


def term_picks(f_options: list[str], requirements: list[str], c_max: int) -> list[str]:
    """
    Pick the required courses to take this term.

    Args:
        f_options: Courses the student could take, from term_options.
        requirements: Courses to plan, most important first.
        c_max: Max courses per term.

    Returns:
        Up to c_max courses, in the same order as requirements.
    """
    t_list = []
    for course in requirements:
        if course in f_options and len(t_list) < c_max:
            t_list.append(course)
    return t_list


def coreqs_met(course: str,
               f_picks: list[str],
               stu_tscpt: dict[str, int],
               courses: dict) -> bool:
    """
    Check if a course's corequisite is taken this term or earlier.

    Only one of the listed corequisites is needed.

    Args:
        course: Course code to check, like "CS136".
        f_picks: Courses picked for this term.
        stu_tscpt: Course -> grade, for courses taken before this term.
        courses: Course info from courses.json.

    Returns:
        True if a corequisite is taken, or the course has none.
    """
    coreqs = courses[course].get("coreqs", [])
    if len(coreqs) == 0:
        return True
    else:
        for coreq in coreqs:
            if coreq in f_picks or coreq in stu_tscpt:
                return True
        return False


def find_course_rm(f_picks: list[str],
                   stu_tscpt: dict[str, int],
                   courses: dict) -> str | None:
    """
    Find the first picked course that can't be taken this term.

    Args:
        f_picks: Courses picked for this term.
        stu_tscpt: Course -> grade, for courses taken before this term.
        courses: Course info from courses.json.

    Returns:
        A course missing its coreq or clashing with another pick.
        None means every pick is fine.
    """
    for course in f_picks:
        if not coreqs_met(course, f_picks, stu_tscpt, courses):
            return course
        if has_antireq(f_picks, courses[course]):
            return course
    return None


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
        terms: Terms in order, earliest first. Each one is a dict:
            {"name": "Winter 2027", "season": "W", "coop": False}
            season is "F", "W" or "S". coop is True for a work term.
        c_max: Max courses per term.
        exp_grade: Grade assumed for planned courses.

    Returns:
        Term name -> its list of courses, or ["co-op"], like
            {"Winter 2027": ["CS136", "CS136L"], "Spring 2027": ["co-op"]}
    """
    t_tscpt = dict(stu_tscpt)
    t_plan = {}
    for term in terms:
        if term["coop"]:
            t_plan[term["name"]] = ["co-op"]

        else:
            t_options = term_options(t_tscpt, courses, term["season"])
            t_picks = term_picks(t_options, requirements, c_max)
            bad_pick = find_course_rm(t_picks, t_tscpt, courses)

            while bad_pick:
                t_options.remove(bad_pick)
                t_picks = term_picks(t_options, requirements, c_max)
                bad_pick = find_course_rm(t_picks, t_tscpt, courses)

            t_plan[term["name"]] = t_picks

            for course in t_picks:
                t_tscpt[course] = exp_grade
    return t_plan


def could_not_place(plan: dict[str, list[str]], requirements: list[str]) -> list[str]:
    """
    List the required courses that did not fit in any term.

    Args:
        plan: Term name -> courses, from undergrad_plan.
        requirements: Courses that were meant to be planned.

    Returns:
        Courses missing from the plan. Empty means all were placed.
    """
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
        terms: Terms in order, same format as in undergrad_plan.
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


def find_term(plan: dict[str, list[str]], course: str) -> str | None:
    """
    Find the term a course is planned in.

    Args:
        plan: Term name -> courses, from undergrad_plan.
        course: Course code to look for, like "MATH138".

    Returns:
        The term name, or None if the course isn't in the plan.
    """
    for term in plan:
        if course in plan[term]:
            return term
    return None


def drop_course(course: str,
                plan: dict[str, list[str]],
                stu_tscpt: dict[str, int],
                courses: dict,
                requirements: list[str],
                terms: list[dict],
                c_max: int,
                exp_grade: int) -> dict:
    """
    Make a new plan after dropping one course.

    Keeps earlier terms the same and plans later terms again.
    Also drops any course that needed the dropped one as a coreq.

    Args:
        course: Course to drop, like "MATH138".
        plan: The old plan, from undergrad_plan.
        stu_tscpt: Course -> grade, for courses already taken.
        courses: Course info from courses.json.
        requirements: Courses to plan, most important first.
        terms: Terms in order, same format as in undergrad_plan.
        c_max: Max courses per term.
        exp_grade: Grade assumed for planned courses.

    Returns:
        The new plan, in the same format as the old one.
    """
    drop_term = find_term(plan, course)
    t_tscpt = dict(stu_tscpt)
    new_plan = {}

    for i, term in enumerate(terms):
        name = term["name"]
        new_plan[name] = list(plan[name])

        if name == drop_term:
            to_remove = course
            while to_remove:
                new_plan[name].remove(to_remove)
                to_remove = find_course_rm(new_plan[name], t_tscpt, courses)

        if not term["coop"]:
            for t_course in new_plan[name]:
                t_tscpt[t_course] = exp_grade

        if name == drop_term:
            later = undergrad_plan(t_tscpt, courses, requirements, terms[i + 1:], c_max, exp_grade)
            new_plan.update(later)
            return new_plan
    return new_plan
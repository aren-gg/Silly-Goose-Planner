def is_student_eligible(stu_tscpt: dict[str, int], desired_course_info: dict) -> bool:
    """
    Check if a student is allowed to take a course.

    Checks antirequisites, prerequisites and minimum grades. Does not
    check terms offered or corequisites.

    Args:
        stu_tscpt: Course -> grade, for courses already taken, like
            {"CS135": 85, "MATH135": 72}
        desired_course_info: One course's info from courses.json, like
            {
                "name": "...",
                "prereqs": [{"CS135": 60, "CS145": 0}],
                "terms": ["F", "W", "S"],
                "antireqs": ["CS146"],
                "coreqs": ["CS136L"],
                "link": "https://..."
            }
            prereqs needs one course from every dict, with at least that
            grade. 0 means no minimum. Only some courses have coreqs.

    Returns:
        True if the student can take the course, False if not.
    """
    if has_antireq(stu_tscpt, desired_course_info): 
        return False
    for prereq in desired_course_info["prereqs"]:
        temp = False
        for course in prereq:
            if (course in stu_tscpt) and (stu_tscpt[course] >= prereq[course]):
                temp = True
        if not temp:
            return False
    return True


def has_antireq(stu_tscpt: dict[str, int] | list[str], desired_course_info: dict) -> bool:
    """
    Check if any antirequisite of a course is in the given courses.

    Args:
        stu_tscpt: Courses to look through. Either a transcript
            (course -> grade) or a list of courses in one term.
        desired_course_info: One course's info, same format as in
            is_student_eligible.

    Returns:
        True if at least one antirequisite is found, False if not.
    """
    for antireq in desired_course_info["antireqs"]:
        if antireq in stu_tscpt:
            return True
    return False


def c_avail(stu_tscpt: dict[str, int], courses: dict) -> list[str]:
    """
    List every course the student is eligible for and has not taken.

    Does not check terms offered or corequisites.

    Args:
        stu_tscpt: Course -> grade, for courses already taken.
        courses: All of courses.json. Course -> its info, with the info
            in the same format as in is_student_eligible.

    Returns:
        Course codes, like ["CS136", "MATH136"].
    """
    t_list = []
    for course in courses:
        if is_student_eligible(stu_tscpt, courses[course]) and course not in stu_tscpt:
            t_list.append(course)
    return t_list


def prereqs_to_text(prereqs: list[dict]) -> str:
    """
    Write a course's prerequisites in words.

    Args:
        prereqs: The "prereqs" list of a course in courses.json.

    Returns:
        Like "(CS135 with at least 60% or CS145)". Empty if it has none.
    """
    groups = []
    for group in prereqs:
        options = []
        for course in group:
            if group[course] == 0:
                options.append(course)
            else:
                options.append(f"{course} with at least {group[course]}%")
        groups.append(f"({' or '.join(options)})")
    return " AND ".join(groups)
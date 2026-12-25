import json

def is_student_eligible(stu_tscpt: dict[str, int], desired_course_info: dict) -> bool:
    """Returns True if student is eligible for a desired course."""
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


def has_antireq(stu_tscpt: dict[str, int], desired_course_info: dict) -> bool:
    """Returns True if student has antirequisite for a desired course."""
    for antireq in desired_course_info["antireqs"]:
        if antireq in stu_tscpt:
            return True
    return False


def c_avail(stu_tscpt: dict[str, int], courses: dict) -> list[str]:
    """Returns a list of available courses is eligible for, without checking terms offered."""
    c_avail_lst = []
    for course in courses:
        if is_student_eligible(stu_tscpt, courses[course]) and course not in stu_tscpt:
            c_avail_lst.append(course)
    return c_avail_lst
        

def main():
    with open("courses.json") as file:
        courses = json.load(file)


if __name__ == "__main__":
    main()
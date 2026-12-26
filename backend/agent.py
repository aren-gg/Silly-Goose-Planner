import json
from pathlib import Path
from typing import TypedDict

from langchain.agents import create_agent
from langchain.tools import tool
from langchain_ollama import ChatOllama
from langgraph.graph import StateGraph, START, END
from langgraph.graph.state import CompiledStateGraph
from pydantic import BaseModel

from planner import undergrad_plan, check_plan, could_not_place, drop_course, find_term
from search import get_index, search_courses
from rules import prereqs_to_text

PROMPTS = Path(__file__).parent / "prompts"
COURSES_FILE = Path(__file__).parent / "courses.json"
LLM = ChatOllama(model="qwen3:8b", temperature=0, reasoning=False)
PROMPT_FILE = PROMPTS / "system_prompt.md"
SYSTEM_PROMPT = PROMPT_FILE.read_text()
EXPLAIN_FILE = PROMPTS / "explain_prompt.md"
EXPLAIN_PROMPT = EXPLAIN_FILE.read_text()
ASK_FILE = PROMPTS / "ask_prompt.md"
ASK_PROMPT = ASK_FILE.read_text()

with open(COURSES_FILE) as file: 
    COURSES = json.load(file)
INDEX = get_index(COURSES)
MAX_TERMS = 12
NEXT_TERM = {"F": ("Winter", "W"), "W": ("Spring", "S"), "S": ("Fall", "F")}

@tool
def find_course_info(question: str) -> list[dict]:
    """
    Find official UW course pages that match a question.

    Use this for any question about what a course teaches or its
    prerequisites, corequisites or antirequisites.

    Args:
        question: What to look for, like "linear algebra" or "CS136".

    Returns:
        Up to 3 courses, each with its code, link and page text.
        Empty means nothing was found.
    """
    return search_courses(INDEX, question)

AGENT = create_agent(model=LLM, 
                     tools=[find_course_info],
                     system_prompt=SYSTEM_PROMPT) 


def ai(question: str) -> str:
    """
    Answer a question about courses, using the official course pages.

    Ollama must be running.

    Args:
        question: What the student asked, like "What does CS136 cover?"

    Returns:
        The AI's answer.
    """
    message = {"role": "user", "content": question}
    reply = AGENT.invoke({"messages": [message]})        
    return reply["messages"][-1].text


# Pydantic stuff
class TakenCourse(BaseModel):
    course: str
    grade: int | None


class Term(BaseModel):
    name: str
    season: str
    coop: bool


class StudentInfo(BaseModel):
    taken: list[TakenCourse]
    requirements: list[str]
    terms: list[Term]
    c_max: int
    exp_grade: int


# LangGraph stuff
class PlanState(TypedDict):
    transcript: dict[str, int]
    requirements: list[str]
    terms: list[dict]
    plan: dict
    c_max: int
    exp_grade: int
    problems: list[str]
    missing: list[str]
    answer: str
    question: str


def read_question(state: PlanState) -> dict:
    """
    Turn the student's message into planner settings.

    Args:
        state: Needs "question", the message the student typed.

    Returns:
        transcript, requirements, terms, c_max and exp_grade.
        Courses with no grade given are left out.
    """
    reader = LLM.with_structured_output(StudentInfo)
    reply = reader.invoke(ASK_PROMPT.format(question=state["question"]))
    info = StudentInfo.model_validate(reply)
    transcript = {}
    for taken in info.taken:
        if taken.grade is not None:
            transcript[taken.course] = taken.grade

    terms = []
    for term in info.terms:
        terms.append(term.model_dump())

    return {"transcript": transcript,
            "requirements": info.requirements,
            "terms": terms,
            "c_max": info.c_max,
            "exp_grade": info.exp_grade}


def mk_plan(state: PlanState) -> dict:
    """
    Make a plan from the settings.

    Args:
        state: Needs transcript, requirements, terms, c_max and exp_grade.

    Returns:
        A dict with "plan", from undergrad_plan.
    """
    plan = undergrad_plan(state["transcript"], 
                          COURSES, 
                          state["requirements"],
                          state["terms"],
                          state["c_max"],
                          state["exp_grade"])
    return {"plan": plan}


def review(state: PlanState) -> dict:
    """
    Check the plan for broken rules and courses that did not fit.

    Args:
        state: Needs plan, transcript, requirements, terms and exp_grade.

    Returns:
        problems, from check_plan, and missing, from could_not_place.
    """
    problems = check_plan(state["plan"],
                          state["transcript"],
                          COURSES,
                          state["terms"],
                          state["exp_grade"])
    missing = could_not_place(state["plan"], state["requirements"])
    return {"problems": problems, "missing": missing}


def add_term(state: PlanState) -> dict:
    """
    Add one more study term after the last one.

    Args:
        state: Needs "terms", with at least one term.

    Returns:
        A dict with "terms", the old terms plus the new one.
    """
    last = state["terms"][-1]
    name, season = NEXT_TERM[last["season"]]
    year = int(last["name"].split()[-1])
    if season == "W":
        year += 1
    new_term = {"name": f"{name} {year}", "season": season, "coop": False}
    return {"terms": state["terms"] + [new_term]}


def output(state: PlanState) -> dict:
    """
    Let the AI explain the finished plan, then add the course links.

    Args:
        state: Needs plan, transcript and missing.

    Returns:
        A dict with "answer", the text to show the student.
    """
    rules = {}
    links = ""
    for term_courses in state["plan"].values():
        for course in term_courses:
            if course in COURSES:
                rules[course] = prereqs_to_text(COURSES[course]["prereqs"])
                links += f"{course}: {COURSES[course]["link"]}\n"
    prompt = EXPLAIN_PROMPT.format(plan=state["plan"],
                                   grades=state["transcript"],
                                   rules=rules,
                                   missing=state["missing"])
    reply = LLM.invoke(prompt)
    return {"answer": f"{reply.text}\n\nLinks:\n{links}"}


def next_step(state: PlanState) -> str: 
    """
    Decide if the plan needs another term or is ready to explain.

    Stops when nothing is missing, there are no terms, the last three
    terms are empty, or there are already MAX_TERMS terms.

    Args:
        state: Needs terms, plan and missing.

    Returns:
        "add_term" or "output", the name of the next node.
    """
    if not state["terms"]:
        return "output"
    last_terms = list(state["plan"].values())[-3:]
    if last_terms == [[], [], []]:
        return "output"
    if state["missing"] and len(state["terms"]) < MAX_TERMS:
        return "add_term"
    return "output"


def mk_planner() -> CompiledStateGraph:
    """
    Build the LangGraph planner.

    It reads the question, makes a plan and checks it. It adds terms until
    everything fits, then explains the plan.

    Returns:
        The graph, ready for .invoke({"question": "..."}).
    """
    agent_builder = StateGraph(PlanState)
    agent_builder.add_node(read_question)
    agent_builder.add_node(mk_plan)
    agent_builder.add_node(review)
    agent_builder.add_node(add_term)
    agent_builder.add_node(output)

    agent_builder.add_edge(START, "read_question")
    agent_builder.add_edge("read_question", "mk_plan")
    agent_builder.add_edge("mk_plan", "review")
    agent_builder.add_conditional_edges("review", next_step, ["add_term", "output"])
    agent_builder.add_edge("add_term", "mk_plan")
    agent_builder.add_edge("output", END)
    return agent_builder.compile()

PLANNER = mk_planner()


def what_if_drop(state: PlanState, course: str) -> str:
    """
    Show what changes if the student drops a course.

    Args:
        state: The finished state from PLANNER.
        course: Course to drop, like "MATH138".

    Returns:
        The courses that moved, then the new plan.
    """
    if find_term(state["plan"], course) is None:
        return f"{course} is not in your plan."

    # make the new plan, adding terms if it needs more room
    new_state = state.copy()
    while True:
        new_plan = drop_course(course, state["plan"], state["transcript"], COURSES,
                               state["requirements"], new_state["terms"],
                               state["c_max"], state["exp_grade"])
        missing = could_not_place(new_plan, state["requirements"])
        if len(missing) <= len(state["missing"]) or len(new_state["terms"]) >= MAX_TERMS:
            break
        new_state["terms"] = add_term(new_state)["terms"]

    # list the courses that moved
    text = f"If you drop {course}:\n"
    for t_course in state["requirements"]:
        old_term = find_term(state["plan"], t_course)
        new_term = find_term(new_plan, t_course)
        if old_term != new_term:
            text += f"{t_course}: {old_term} -> {new_term}\n"

    # list the new plan
    text += "\nNew plan:\n"
    for term in new_plan:
        text += f"{term}: {', '.join(new_plan[term])}\n"
    return text
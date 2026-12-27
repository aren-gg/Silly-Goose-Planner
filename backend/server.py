"""
Connect the website in frontend/ to the planner.

Run from the main folder: python backend/server.py
Then open http://localhost:8000
"""
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import BoundedSemaphore, Lock

from changes import (KINDS, MAX_YEARS, add_required, move_class, put_class, remove_class,
                     switch_term, update)
from full_plan import (CATALOG, MAX_TERMS, find_electives, find_spots, lay_out, list_moves,
                       met_by, solve, solve_drop, when, why_missing)
from graduation import REQUIRED, TERM_COURSES, counts_for, is_advanced, is_open, list_advanced
from helper import HELPER, ask_course, read_student
from history import USUAL, guess_level, guess_past, label_all, place_past
from planner import find_term
from rules import prereqs_to_text
from sequences import LEVELS, SEQUENCES
from specializations import SPECIALIZATIONS

SITE = Path(__file__).parent.parent / "frontend"
PORT = int(os.environ.get("PORT", 8000))
MAX_BODY = 50_000
MAX_HISTORY = 6
MAX_PAST = 30  # terms before now
MAX_QUESTION = 1_000  # letters in one message to the AI
MAX_LINE = 5  # AI messages running or waiting at once
MAX_ASKS = 30  # AI messages one visitor can send in ASK_TIME
ASK_TIME = 600  # seconds
PAGES = {
    "/": ("index.html", "text/html"),
    "/plan": ("plan.html", "text/html"),
    "/goose.svg": ("goose.svg", "image/svg+xml"),
    "/preview.png": ("preview.png", "image/png"),
    "/style.css": ("style.css", "text/css"),
    "/book.css": ("book.css", "text/css"),
    "/goose.js": ("goose.js", "text/javascript"),
    "/campus.js": ("campus.js", "text/javascript"),
    "/chat.js": ("chat.js", "text/javascript"),
    "/plan.js": ("plan.js", "text/javascript"),
    "/scenes.js": ("scenes.js", "text/javascript"),
}


def clean_code(course: str) -> str:
    """
    Write a course code the way courses.json does.

    Args:
        course: Course code as the student typed it, like "math 138".

    Returns:
        The code with no spaces, in capitals, like "MATH138".
    """
    return "".join(course.split()).upper()


def read_settings(data: dict) -> dict:
    """
    Check what the page sent and turn it into planner settings.

    Raises a ValueError the student can read if something is wrong.

    Args:
        data: The form from the page, like
            {
                "transcript": {"CS135": 85},
                "requirements": ["CS136"],
                "terms": [{"name": "Winter 2027", "season": "W", "coop": False}],
                "exp_grade": 70,
                "after": {"CS136": "Fall 2027"},
                "off": ["Spring 2027"],
                "spec": "ai",
                "load": 5,
                "sequence": "1",
                "year": 2031,
                "level": "2B",
                "took": {"CS135": "Fall 2025"},
                "past": {"Fall 2025": "study"}
            }
            after is the earliest term for a moved class. off is the
            terms away from school. spec is a key of SPECIALIZATIONS.
            load is the most classes in a term. sequence is a key of
            SEQUENCES, and year is when they graduate. level is the next
            school term. took is when they took a finished class, and past
            is what each term before now was for. These can be left out.

    Returns:
        The same keys as data, cleaned up, plus "courses", the rules of
        each required course, and "auto", the classes they must take.
    """
    transcript = {}
    for course, grade in data["transcript"].items():
        grade = int(grade)
        if not 0 <= grade <= 100:
            raise ValueError(f"The grade for {course} must be from 0 to 100.")
        transcript[clean_code(course)] = grade

    requirements = []
    for course in data["requirements"]:
        course = clean_code(course)
        if course not in requirements and course not in transcript:
            requirements.append(course)

    terms = []
    for term in data["terms"]:
        if term["season"] not in ("F", "W", "S"):
            raise ValueError("A term must be Fall, Winter or Spring.")
        terms.append({"name": str(term["name"]),
                      "season": term["season"],
                      "coop": bool(term["coop"])})
    if not 1 <= len(terms) <= MAX_TERMS:
        raise ValueError(f"Add between 1 and {MAX_TERMS} terms.")

    exp_grade = int(data["exp_grade"])
    if not 0 <= exp_grade <= 100:
        raise ValueError("The expected grade must be from 0 to 100.")

    after = {}
    for course, name in data.get("after", {}).items():
        when(name)  # makes sure it's a real term name
        after[clean_code(course)] = name

    spec = str(data.get("spec") or "")
    if spec and spec not in SPECIALIZATIONS:
        raise ValueError("That is not a specialization.")
    load = int(data.get("load") or TERM_COURSES)
    if not 1 <= load <= TERM_COURSES:
        raise ValueError(f"A term has 1 to {TERM_COURSES} classes.")

    sequence = str(data.get("sequence") or "")
    if sequence and sequence not in SEQUENCES:
        raise ValueError("That is not a co-op sequence.")

    level = str(data.get("level") or "") or guess_level(transcript)
    if level not in LEVELS:
        raise ValueError("A school term is 1A to 4B.")
    first = min([*(t["name"] for t in terms), *map(str, data.get("off", []))], key=when)
    past = data.get("past")
    if past is None:
        coop = bool(data.get("coop") or sequence or any(t["coop"] for t in terms))
        past = guess_past(first, level, coop, sequence)
    if len(past) > MAX_PAST or not set(past.values()) <= set(KINDS):
        raise ValueError("A past term was for study, co-op or time off.")
    # a class only counts as finished if its term is over
    past = {name: past[name] for name in sorted(past, key=when) if when(name) < when(first)}
    took = {clean_code(course): str(name) for course, name in (data.get("took") or {}).items()}

    return update({"level": level, "past": past, "took": took, "sequence": sequence,
                   "year": int(data.get("year") or 0),
                   "transcript": transcript, "requirements": requirements, "terms": terms,
                   "spec": spec, "load": load, "off": [str(name) for name in data.get("off", [])],
                   "exp_grade": exp_grade, "after": after})


def describe(state: dict, keep: int) -> dict:
    """
    Turn a finished state into what the page shows.

    Args:
        state: The finished state from solve or solve_drop.
        keep: How many terms the student gave. Empty terms after those
            are left out.

    Returns:
        level, past (every term before now, with its kind and finished courses),
        terms, missing, problems, degree, special, required (the classes
        they must take that aren't in the plan), names (finished course ->
        full name), and details, the rules and link of each planned course.
    """
    terms = [{**term, "courses": [] if term["coop"] else state["plan"][term["name"]],
              "slots": state["slots"][term["name"]]} for term in state["terms"]]
    while len(terms) > keep and not terms[-1]["courses"] and not terms[-1]["slots"]:
        terms.pop()

    labels = label_all(state["past"], terms, state["level"])
    placed = place_past(state)
    past = [{"name": name, "season": name[0], "kind": kind, "coop": kind == "coop",
             "label": labels.get(name, ""), "courses": placed.get(name, []), "slots": []}
            for name, kind in state["past"].items()]
    for term in terms:
        term["label"] = labels.get(term["name"], "")

    details = {}
    advanced = list_advanced()
    normal = {adv: course for course, adv in advanced.items()}
    taken = dict(state["transcript"])
    for term in terms:
        for course in term["courses"]:
            info = CATALOG[course]
            groups = []
            for group in info["prereqs"]:
                met = met_by(group, taken)
                groups.append({"rule": prereqs_to_text([group])[1:-1],
                               "met": met,
                               "planned": find_term(state["plan"], met) if met else None,
                               "grade": taken.get(met)})
            details[course] = {"name": info["name"], "link": info["link"],
                               "groups": groups, "coreqs": info.get("coreqs", []),
                               "antireqs": info["antireqs"], "note": info.get("note", ""),
                               "advanced": advanced.get(course, ""), "normal": normal.get(course, "")}
        for course in term["courses"]:
            taken[course] = state["exp_grade"]

    missing = [{"course": c, "why": why_missing(c, state)} for c in state["missing"]]
    names = {c: CATALOG[c]["name"] for c in state["transcript"] if c in CATALOG}
    return {"past": past, "level": state["level"], "names": names, "terms": terms, "missing": missing,
            "degree": state["degree"],
            "problems": state["problems"], "special": state["special"], "details": details,
            "required": [c for c in state["auto"] if c not in state["requirements"]]}


def api_plan(data: dict) -> dict:
    """
    Make a plan from the form.

    Args:
        data: The form from the page, same format as in read_settings.

    Returns:
        Everything from describe, plus spots from find_spots.
    """
    settings = read_settings(data)
    state = solve(settings)
    return {**describe(state, len(settings["terms"])), "spots": find_spots(state)}


def show_change(old: dict, settings: dict, said: str) -> dict:
    """
    Turn a finished change into what the page shows and saves.

    Args:
        old: The settings before the change.
        settings: The settings after the change, from changes.py.
        said: What happened, in the goose's words.

    Returns:
        The same as api_plan, plus "said", and "saved", the settings the
        page has to remember.
    """
    new = solve(settings)
    keep = ("requirements", "after", "terms", "off", "spec", "load", "year", "sequence",
            "exp_grade", "transcript", "took")
    return {**describe(new, len(settings["terms"])), "spots": find_spots(new),
            "moves": list_moves(solve(old), new), "said": said,
            "saved": {key: settings[key] for key in keep if key in settings}}


def api_move(data: dict) -> dict:
    """
    Move one planned class to another term.

    Args:
        data: The form from the page, same format as in read_settings,
            plus "course" and "to", a term name.

    Returns:
        The same as show_change.
    """
    settings = read_settings(data)
    return show_change(settings, *move_class(settings, clean_code(data["course"]), data["to"]))


def api_drop(data: dict) -> dict:
    """
    Show what changes if the student drops one planned class.

    Args:
        data: The form from the page, same format as in read_settings,
            plus "course".

    Returns:
        Everything from describe, plus dropped and moves.
    """
    settings = read_settings(data)
    course = clean_code(data["course"])
    old = solve(settings)
    if find_term(old["plan"], course) is None:
        raise ValueError(f"{course} is not in your plan.")

    new = solve_drop(old, course)
    return {**describe(new, len(settings["terms"])), "dropped": course,
            "moves": list_moves(old, new)}


def api_add(data: dict) -> dict:
    """
    Add a class to the plan, and any class it needs first.

    Args:
        data: The form from the page, same format as in read_settings,
            plus "course" and "term", the best term for it or "".

    Returns:
        The same as show_change.
    """
    settings = read_settings(data)
    return show_change(settings, *put_class(settings, clean_code(data["course"]), str(data["term"])))


def api_remove(data: dict) -> dict:
    """
    Take a class out of the plan.

    Args:
        data: The form from the page, same format as in read_settings,
            plus "course".

    Returns:
        The same as show_change.
    """
    settings = read_settings(data)
    return show_change(settings, *remove_class(settings, clean_code(data["course"])))


def api_required(data: dict) -> dict:
    """
    Put back every class they must take.

    Args:
        data: The form from the page, same format as in read_settings.

    Returns:
        The same as show_change.
    """
    settings = read_settings(data)
    return show_change(settings, *add_required(settings))


def api_term(data: dict) -> dict:
    """
    Make a term a study term, a co-op term, or time off.

    Args:
        data: The form from the page, same format as in read_settings,
            plus "to", a term name, and "kind", a key of KINDS.

    Returns:
        The same as show_change.
    """
    settings = read_settings(data)
    if data["kind"] not in KINDS:
        raise ValueError("A term is for study, co-op or time off.")
    return show_change(settings, *switch_term(settings, data["to"], data["kind"]))


def api_find(data: dict) -> dict:
    """
    Search the electives.

    Args:
        data: The form from the page, same format as in read_settings,
            plus "query", "part" and "term". See find_electives.

    Returns:
        The same as find_electives.
    """
    return find_electives(solve(read_settings(data)), str(data["query"]),
                          str(data["part"]), str(data["term"]))


def api_course(data: dict) -> dict:
    """
    Get the rules of one course, and say if it can be added.

    Args:
        data: The form from the page, same format as in read_settings,
            plus "course" and "term", the best term for it or "".

    Returns:
        name, link, needs (its prerequisites in words), coreqs, antireqs
        and note, plus "fits", the term it would go in, and "why", the
        reason if it can't.
    """
    settings = read_settings(data)
    course = clean_code(data["course"])
    if course not in CATALOG:
        raise ValueError(f"I don't have {course}.")
    info = CATALOG[course]
    fits, why = "", ""
    try:
        new, _ = put_class(settings, course, str(data["term"]))
        fits = find_term(solve(new)["plan"], course)
    except ValueError as error:
        why = str(error)
    return {"name": info["name"], "link": info["link"], "needs": prereqs_to_text(info["prereqs"]),
            "coreqs": info.get("coreqs", []), "antireqs": info["antireqs"],
            "note": info.get("note", ""), "fits": fits, "why": why}


def list_catalog() -> list[dict]:
    """
    List every elective a CS student can take, for the Electives page.

    Returns:
        One dict per course, like
            {"code": "CS348", "name": "...", "terms": ["F", "W"], "parts": ["cs3"],
             "advanced": False, "free": True}
            parts is the ids of the spots it can fill, from counts_for.
            free is True if it needs nothing first.
    """
    parts = ("comm1", "comm2", "cs1", "cs2", "cs3", "arts", "arts2", "science", "science2", "either",
             "deep", "free")
    groups = {f"{key}:{i}": group["courses"] for key, spec in SPECIALIZATIONS.items()
              for i, group in enumerate(spec["groups"])}
    found = []
    for course, info in sorted(CATALOG.items()):
        special = [part for part, courses in groups.items() if course in courses]
        # one that only a specialization can take doesn't fill the normal spots
        normal = [part for part in parts if counts_for(course, part)] if is_open(course, "") else []
        if not normal and not special:
            continue
        found.append({"code": course, "name": info["name"], "terms": info["terms"],
                      "parts": normal + special,
                      "advanced": is_advanced(course),
                      "free": not info["prereqs"] and not info.get("level")})
    return found


def api_start(data: dict) -> dict:
    """
    Make the first plan, from now until graduation.

    Args:
        data: "transcript", "spec" and "exp_grade", the same as in
            read_settings, plus "first", the next term, "year", the year
            they want to graduate, "coop", True or False, and "wants",
            the classes they already picked.

    Returns:
        "terms" and "load" from lay_out, "past" from guess_past, and
        "requirements", the classes they must take and then their own picks.
    """
    year, first = int(data["year"]), str(data["first"])
    if not when(first) // 3 <= year <= when(first) // 3 + MAX_YEARS:
        raise ValueError(f"Pick a year from {when(first) // 3} to {when(first) // 3 + MAX_YEARS}.")
    data = {**data, "year": year}
    # read_settings needs a term, and lay_out makes the real ones
    settings = read_settings({**data, "requirements": data["wants"],
                              "terms": [{"name": first, "season": first[0], "coop": False}]})
    wants = [*settings["auto"], *[c for c in settings["requirements"] if c not in settings["auto"]]]
    settings.update(requirements=wants, courses={c: CATALOG[c] for c in wants if c in CATALOG})
    return {**lay_out(settings, first, year, bool(data["coop"])), "requirements": wants,
            "past": settings["past"]}


def api_read(data: dict) -> dict:
    """
    Let the AI fill in the first answers from the student's own words.

    Args:
        data: A dict with "question", the message the student typed.

    Returns:
        year, taken, spec and coop. See read_student.
    """
    info = read_student(str(data["question"]))
    return {**info, "taken": [{**t, "course": clean_code(t["course"])} for t in info["taken"]]}


def api_ask(data: dict) -> dict:
    """
    Answer a question about a course from the official pages.

    Args:
        data: A dict with "question", the message the student typed.

    Returns:
        A dict with "answer", the AI's reply.
    """
    return {"answer": ask_course(str(data["question"]))}


def api_help(data: dict) -> dict:
    """
    Let the AI help with the plan the student is looking at, or change it.

    Args:
        data: The form from the page, same format as in read_settings,
            plus "question", "history", the last messages, and "part" and
            "term", the spot they tapped. See find_electives.

    Returns:
        "answer", what the goose says, and "picks", up to 3 classes in the
        same format as in find_electives. If the plan changed, also "plan",
        the same as show_change, and "show", the term to open.
    """
    settings = read_settings(data)
    reply = HELPER.invoke({"question": str(data["question"]), "settings": settings,
                           "history": [str(line) for line in data["history"][-MAX_HISTORY:]],
                           "plan": solve(settings),
                           "part": str(data["part"]), "term": str(data["term"])})
    answer = {"answer": reply["answer"], "picks": reply["picks"]}
    if reply["settings"] != settings:
        answer.update(plan=show_change(settings, reply["settings"], reply["answer"]),
                      show=reply["show"])
    return answer


API = {"/api/plan": api_plan, "/api/move": api_move, "/api/drop": api_drop, "/api/add": api_add,
       "/api/remove": api_remove, "/api/required": api_required, "/api/term": api_term,
       "/api/find": api_find, "/api/course": api_course,
       "/api/start": api_start, "/api/read": api_read, "/api/ask": api_ask, "/api/help": api_help}
USES_AI = ("/api/read", "/api/ask", "/api/help")
LINE = BoundedSemaphore(MAX_LINE)
AI_TURN = Lock()  # the AI answers one message at a time
ASKS_LOCK = Lock()
ASKS: dict[str, list[float]] = {}


def can_ask(visitor: str, now: float) -> bool:
    """
    Check if a visitor can send another AI message, and count it.

    Args:
        visitor: Their IP address, like "100.64.0.1".
        now: The time in seconds, from time.monotonic().

    Returns:
        False if they already sent MAX_ASKS messages in the last ASK_TIME
        seconds.
    """
    with ASKS_LOCK:
        for name in list(ASKS):
            ASKS[name] = [sent for sent in ASKS[name] if now - sent < ASK_TIME]
            if not ASKS[name]:
                del ASKS[name]
        if len(ASKS.get(visitor, [])) >= MAX_ASKS:
            return False
        ASKS.setdefault(visitor, []).append(now)
        return True


class Handler(BaseHTTPRequestHandler):
    """Send the page's files, and pass its requests to the functions above."""
    timeout = 30  # seconds to wait for a slow visitor before hanging up

    def reply(self, status: int, body: bytes, kind: str) -> None:
        """
        Send one answer back to the browser.

        Args:
            status: HTTP status number, like 200 for OK or 404 for not found.
            body: What to send, as bytes.
            kind: What the body is, like "text/html".
        """
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def reply_json(self, status: int, data: dict | list) -> None:
        """
        Send data back to the browser as JSON.

        Args:
            status: HTTP status number, like 200 or 404.
            data: What to send.
        """
        self.reply(status, json.dumps(data).encode(), "application/json")

    def run_ai(self, data: dict) -> dict | None:
        """
        Run one of the AI functions when it's this message's turn.

        Args:
            data: What the page sent. Needs "question".

        Returns:
            What the function in API returns, or None if the message was
            turned away. The visitor has then already been told why.
        """
        if len(str(data["question"])) > MAX_QUESTION:
            self.reply_json(400, {"error": "That message is too long. Try a shorter one."})
            return None
        # Vercel puts the visitor's real address in X-Real-Ip, and the tunnel puts it in the other one
        sent_by = self.headers.get("X-Real-Ip") or self.headers.get("X-Forwarded-For", self.client_address[0])
        if not can_ask(sent_by.split(",")[-1].strip(), time.monotonic()):
            self.reply_json(429, {"error": "That's a lot of messages. Give the goose a few minutes to rest."})
            return None
        if not LINE.acquire(blocking=False):
            self.reply_json(503, {"error": "The goose is busy with other students. Try again in a minute."})
            return None
        try:
            with AI_TURN:
                return API[self.path](data)
        finally:
            LINE.release()

    def do_GET(self) -> None:
        """
        Send a page, one of its files, or the lists of courses and specializations.

        BaseHTTPRequestHandler calls this when the browser asks for something.
        """
        path = self.path.split("?")[0]
        if path in PAGES:
            name, kind = PAGES[path]
            self.reply(200, (SITE / name).read_bytes(), kind)
        elif path == "/api/courses":
            self.reply_json(200, {"courses": [{"code": c, "name": CATALOG[c]["name"]} for c in CATALOG],
                                  "required": REQUIRED,
                                  "usual": USUAL,
                                  "sequences": SEQUENCES,
                                  "specs": {key: s["name"] for key, s in SPECIALIZATIONS.items()}})
        elif path == "/api/catalog":
            self.reply_json(200, list_catalog())
        else:
            self.reply_json(404, {"error": "There is nothing at this address."})

    def do_POST(self) -> None:
        """
        Run one of the functions in API with the data the page sent.

        BaseHTTPRequestHandler calls this when the browser sends something.
        Problems are sent back as {"error": "..."}.
        """
        if self.path not in API:
            self.reply_json(404, {"error": "There is nothing at this address."})
            return
        # other websites can't send JSON here without the browser asking first
        if self.headers.get("Content-Type") != "application/json":
            self.reply_json(415, {"error": "Send JSON."})
            return

        try:
            size = int(self.headers.get("Content-Length", 0))
            if size > MAX_BODY:
                self.reply_json(413, {"error": "That message is too long."})
                return
            data = json.loads(self.rfile.read(size))
        except ValueError:
            self.reply_json(400, {"error": "The page sent something I can't read."})
            return

        try:
            answer = self.run_ai(data) if self.path in USES_AI else API[self.path](data)
            if answer is not None:
                self.reply_json(200, answer)
        except BrokenPipeError:
            pass
        except Exception as error:
            print(f"{self.path}: {type(error).__name__}: {error}", file=sys.stderr)
            if self.path in USES_AI:
                self.reply_json(503, {"error": "The goose can't answer right now. Try again in a minute."})
            elif type(error) is ValueError and "invalid literal" not in str(error):  # that one is Python's
                self.reply_json(400, {"error": str(error)})
            else:
                self.reply_json(400, {"error": "Something in the form is missing or wrong."})


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Silly Goose Planner is at http://localhost:{PORT}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")

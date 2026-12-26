from agent import PLANNER, ai, what_if_drop

HELP = """Silly Goose Planner

plan <your message>   make a plan
drop <course>         see what changes if you drop a class
quit                  stop
Anything else is a question about a course.

For a plan, give your classes with grades, the classes you want, and your terms.
I don't check program enrolment or department permission, and terms can change."""


def chat() -> None:
    """Talk to the planner in the terminal until the user types quit."""
    print(HELP)
    state = None

    while True:
        text = input("\nYou: ").strip()

        if text == "quit":
            break
        elif text.startswith("plan "):
            state = PLANNER.invoke({"question": text[5:]})
            if state["terms"]:
                print(state["answer"])
            else:
                print("Tell me your terms too, like Winter 2027.")
        elif text.startswith("drop "):
            course = text[5:].replace(" ", "").upper()
            if state is None:
                print("Make a plan first.")
            else:
                print(what_if_drop(state, course))
        else:
            print(ai(text))


if __name__ == "__main__":
    chat()
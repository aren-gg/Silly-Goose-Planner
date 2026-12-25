import html
import re
from pathlib import Path

import requests
from llama_index.core import (
    Document,
    StorageContext,
    VectorStoreIndex,
    load_index_from_storage,
)
from llama_index.embeddings.ollama import OllamaEmbedding
from llama_index.core.indices.base import BaseIndex

API = "https://uwaterloocm.kuali.co/api/v1/catalog/course/67e557ed6ed2fe2bd3a38956/"
INDEX_DIR = Path(__file__).parent / "storage"
EMBED_MODEL = OllamaEmbedding(model_name="embeddinggemma")


def get_page(one_course: dict) -> dict:
    """
    Get a course's page from the official UW calendar.

    Args:
        one_course: One course's info from courses.json, same format as
            in is_student_eligible. Only its link is used.

    Returns:
        The page as a dict, like
            {
                "__catalogCourseId": "CS136",
                "title": "...",
                "description": "...",
                "prerequisites": "<div>...",
                "corequisites": "<div>...",
                "antirequisites": "<div>..."
            }
            The rules are HTML. A course with no rule of a kind does not
            have that key. There are other keys we do not use.
    """
    url = API + one_course["link"].split("/")[-1]
    response = requests.get(url, timeout=30)
    return response.json()


def format_txt(txt: str) -> str:
    """
    Turn HTML into clean, plain text.

    Removes tags, turns codes like &amp; into symbols, and squeezes
    extra spaces.

    Args:
        txt: Text that may have HTML in it, like
            "<div>Hello <b>goose</b></div>"

    Returns:
        The plain text, like "Hello goose".
    """
    temp1 = re.sub(r"<[^>]+>", " ", txt)
    temp2 = html.unescape(temp1)
    return " ".join(temp2.split())


def get_course_text(f_page: dict) -> str:
    """
    Join the useful parts of a course's page into one text.

    Args:
        f_page: A course's page, from get_page.

    Returns:
        The code and title, description, prerequisites, corequisites
        and antirequisites, each on its own line. Missing parts say
        "None listed".
    """
    str_title = f"{f_page.get("__catalogCourseId")}: {f_page.get("title")}"
    str_desc = f"Description: {format_txt(f_page.get("description", "None listed"))}"
    str_prereq = f"Prerequisites: {format_txt(f_page.get("prerequisites", "None listed"))}"
    str_coreq = f"Corequisites: {format_txt(f_page.get("corequisites", "None listed"))}"
    str_antireq = f"Antirequisites: {format_txt(f_page.get("antirequisites", "None listed"))}"
    return f"{str_title}\n{str_desc}\n{str_prereq}\n{str_coreq}\n{str_antireq}"                                                       


# LlamaIndex stuff
def mk_docs(courses: dict) -> list[Document]:
    """
    Make one LlamaIndex Document for each course.

    Gets every page from the calendar, so it takes a while.

    Args:
        courses: Course info from courses.json.

    Returns:
        One Document per course. Each has the course text, and metadata
        like {"course": "CS136", "link": "https://..."}
    """
    docs = []
    for course in courses:
        info = get_course_text(get_page(courses[course]))
        doc = Document(text=info, metadata={"course": course, "link": courses[course]['link']})
        docs.append(doc)
    return docs


def mk_index(docs: list[Document]) -> VectorStoreIndex:
    """
    Build a searchable index from the documents.

    Ollama must be running, since it turns each text into numbers.

    Args:
        docs: Course documents, from mk_docs.

    Returns:
        An index that can be searched by meaning.
    """
    return VectorStoreIndex.from_documents(docs, embed_model=EMBED_MODEL)


def search_courses(f_index: BaseIndex, question: str) -> list[dict]:
    """
    Find the courses whose pages best match a question.

    Args:
        f_index: The course index, from get_index.
        question: What to look for, like "linear algebra".

    Returns:
        Up to 3 courses, best match first, like
            [{"course": "MATH136", "link": "https://...", "text": "..."}]
            Empty means nothing matched well enough.
    """
    retriver = f_index.as_retriever(similarity_top_k=3)
    found = []
    for result in retriver.retrieve(question):
        if result.get_score() >= 0.3:
            found.append({"course": result.metadata["course"], 
                          "link": result.metadata["link"],
                          "text": result.text})
    return found


def get_index(courses: dict) -> BaseIndex:
    """
    Load the saved index, or build and save it if there is none.

    Delete the storage folder after changing courses.json, so the
    index gets built again.

    Args:
        courses: Course info from courses.json.

    Returns:
        The course index, ready for search_courses.
    """
    if INDEX_DIR.exists():
        storage = StorageContext.from_defaults(persist_dir=str(INDEX_DIR))
        return load_index_from_storage(storage, embed_model=EMBED_MODEL)
    index = mk_index(mk_docs(courses))
    index.storage_context.persist(persist_dir=str(INDEX_DIR))
    return index
import json
import requests
import html
import re
from pathlib import Path
from llama_index.core import (
    Document, 
    StorageContext,
    VectorStoreIndex,
    load_index_from_storage
)
from llama_index.embeddings.ollama import OllamaEmbedding


API = "https://uwaterloocm.kuali.co/api/v1/catalog/course/67e557ed6ed2fe2bd3a38956/"
COURSES_FILE = Path(__file__).parent / "courses.json"
EMBED_MODEL = OllamaEmbedding(model_name="embeddinggemma")


def get_page(one_course: dict) -> dict:
    url = API + one_course["link"].split("/")[-1]
    response = requests.get(url, timeout=30)
    return response.json()


def format_txt(txt: str) -> str:
    temp1 = re.sub(r"<[^>]+>", " ", txt)
    temp2 = html.unescape(temp1)
    return " ".join(temp2.split())


def get_course_text(f_page: dict) -> str:
    str_title = f"{f_page.get("__catalogCourseId")}: {f_page.get("title")}"
    str_desc = f"Description: {format_txt(f_page.get("description", "None listed"))}"
    str_prereq = f"Prerequisites: {format_txt(f_page.get("prerequisites", "None listed"))}"
    str_coreq = f"Corequisites: {format_txt(f_page.get("corequisites", "None listed"))}"
    str_antireq = f"Antirequisites: {format_txt(f_page.get("antirequisites", "None listed"))}"
    return f"{str_title}\n{str_desc}\n{str_prereq}\n{str_coreq}\n{str_antireq}"                                                       


# LlamaIndex stuff
def mk_docs(courses: dict) -> list[Document]:
    docs = []
    for course in courses:
        info = get_course_text(get_page(courses[course]))
        doc = Document(text=info, metadata={"course": course, "link": courses[course]['link']})
        docs.append(doc)
    return docs


def mk_index(docs: list[Document]) -> VectorStoreIndex:
    return VectorStoreIndex.from_documents(docs, embed_model=EMBED_MODEL)

def search_courses(f_index: VectorStoreIndex, question: str) -> list[dict]:
    retriver = f_index.as_retriever(similarity_top_k=3)
    found = []
    for result in retriver.retrieve(question):
        if result.get_score() >= 0.3:
            found.append({"course": result.metadata["course"], 
                          "link": result.metadata["link"],
                          "text": result.text})
    return found

if __name__ == "__main__":
    with open(COURSES_FILE) as file:
        courses = json.load(file)
    page = get_page(courses["CS136"])
    print(get_course_text(page))
    print()
    print(get_course_text(get_page(courses["CS135"])))
"""The policy wording and the claims manual, section by section."""

import re

from fastapi import HTTPException

from backend import db
from backend.models import DocumentContents, SearchResult, Section, SectionTitle

DOCUMENTS = {
    "policy_wording": ("policy_wording.md", "policy_wording_version", "policy wording"),
    "claims_manual": ("claims_manual.md", "claims_manual_version", "claims manual"),
}
HEADING = re.compile(r"^## (\d+)\. (.+)$", re.MULTILINE)
SEARCH_RESULTS = 3
SHORTEST_WORD = 3


def text_of(document_id: str) -> str:
    """Read a document, or raise a 404."""
    if document_id not in DOCUMENTS:
        raise HTTPException(404, f"There is no document {document_id}.")
    return (db.DATA / DOCUMENTS[document_id][0]).read_text(encoding="utf-8")


def sections(document_id: str) -> list[Section]:
    """Split a document at its numbered headings."""
    parts = HEADING.split(text_of(document_id))
    return [
        Section(
            document_id=document_id,
            number=parts[i],
            title=parts[i + 1].strip(),
            text=parts[i + 2].strip(),
        )
        for i in range(1, len(parts), 3)
    ]


def contents(document_id: str) -> DocumentContents:
    """Return a document's title, version and section titles."""
    _, version_key, _ = DOCUMENTS[document_id]
    return DocumentContents(
        document_id=document_id,
        title=text_of(document_id).splitlines()[0].removeprefix("# "),
        version=db.company()[version_key],
        sections=[
            SectionTitle(number=s.number, title=s.title) for s in sections(document_id)
        ],
    )


def section(document_id: str, number: str) -> Section:
    """Return one section of a document, or raise a 404."""
    for found in sections(document_id):
        if found.number == number:
            return found
    name = DOCUMENTS[document_id][2]
    raise HTTPException(404, f"There is no section {number} in the {name}.")


def search(query: str) -> list[SearchResult]:
    """Rank the sections by how many of the query's words they hold, then how often."""
    words = {
        word
        for word in re.findall(r"[a-z]+", query.lower())
        if len(word) >= SHORTEST_WORD
    }
    ranked = []
    for document_id in DOCUMENTS:
        for found in sections(document_id):
            text = f"{found.title}\n{found.text}".lower()
            matched = [word for word in words if word in text]
            if not matched:
                continue
            paragraphs = [
                paragraph
                for paragraph in found.text.split("\n\n")
                if any(word in paragraph.lower() for word in matched)
            ]
            score = (len(matched), sum(text.count(word) for word in matched))
            result = SearchResult(
                document_id=document_id,
                number=found.number,
                title=found.title,
                paragraphs=paragraphs,
            )
            ranked.append((score, result))
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    return [result for _, result in ranked[:SEARCH_RESULTS]]

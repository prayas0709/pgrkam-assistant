"""Retrieval over the sample corpus, with citations and a refusal path.

Deliberately not a language model: it scores the question against the corpus,
answers from the matched documents only, and cites them by id. When nothing
scores high enough it refuses and says what it does have. That makes the two
behaviours the task cares about - citation and refusal - testable.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data" / "corpus.json"
STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "for", "on", "with", "is", "are", "be",
    "can", "i", "my", "me", "what", "which", "who", "how", "do", "does", "any", "there",
    "am", "was", "were", "it", "this", "that", "these", "those", "post", "posts", "job", "jobs",
    "apply", "application", "government", "govt", "punjab", "please", "tell", "about", "have",
}
MIN_SCORE = 1.35

# Questions that map to one rule, so a short question like "how do I apply" still lands.
# Ordered most specific first: "application fee" must land on the fee rule, not
# on the how-to-apply rule, so the fee words are checked before the apply words.
RULE_INTENTS = (
    ("application fee", "R3"), ("fee", "R3"), ("fees", "R3"), ("payment", "R3"), ("cost", "R3"),
    ("domicile", "R2"), ("residence", "R2"),
    ("relaxation", "R1"), ("relax", "R1"), ("age limit", "R1"),
    ("physical", "R5"), ("height", "R5"), ("chest", "R5"), ("endurance", "R5"),
    ("punjabi", "R6"), ("language", "R6"),
    ("apply", "R4"), ("application", "R4"), ("online", "R4"),
)

# Topics the sample dataset deliberately does not cover. Asking about one gets a
# refusal that names the gap instead of the nearest listing.
NOT_COVERED = {
    "salary": "pay and salary details", "pay": "pay and salary details",
    "scale": "pay and salary details", "payband": "pay and salary details",
    "syllabus": "the exam syllabus", "admit": "admit cards",
    "result": "results", "cutoff": "cut-offs", "interview": "interview schedules",
}


@dataclass
class Doc:
    id: str
    kind: str
    title: str
    text: str
    fields: dict

    def as_citation(self) -> dict:
        return {"id": self.id, "kind": self.kind, "title": self.title}


@lru_cache(maxsize=1)
def corpus() -> list[Doc]:
    raw = json.loads(DATA.read_text())
    docs = []
    for item in raw["listings"]:
        docs.append(Doc(item["id"], "listing", item["title"], item["text"], {
            "department": item.get("department", ""),
            "qualification": item.get("qualification", ""),
            "age": item.get("age", ""),
            "vacancies": item.get("vacancies"),
            "last_date": item.get("last_date", ""),
        }))
    for item in raw["rules"]:
        docs.append(Doc(item["id"], "rule", item["title"], item["text"], {}))
    return docs


def tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w for w in words if w not in STOPWORDS and len(w) > 1]


@lru_cache(maxsize=1)
def _index() -> tuple[dict[str, dict[str, float]], dict[str, float]]:
    docs = corpus()
    freq: dict[str, dict[str, float]] = {}
    df: dict[str, float] = {}
    for doc in docs:
        body = tokens(doc.title + " " + doc.text + " " + " ".join(str(v) for v in doc.fields.values()))
        counts: dict[str, float] = {}
        for word in body:
            counts[word] = counts.get(word, 0.0) + 1.0
        freq[doc.id] = counts
        for word in counts:
            df[word] = df.get(word, 0.0) + 1.0
    total = len(docs)
    idf = {word: math.log(1 + total / (1 + count)) for word, count in df.items()}
    return freq, idf


def score_docs(question: str) -> list[tuple[float, Doc]]:
    freq, idf = _index()
    query = tokens(question)
    scored = []
    for doc in corpus():
        counts = freq[doc.id]
        score = sum(counts.get(word, 0.0) * idf.get(word, 0.0) for word in query)
        # A whole-phrase hit is worth more than scattered words.
        if question.lower().strip(" ?.") and question.lower().strip(" ?.") in doc.text.lower():
            score += 1.5
        if score > 0:
            scored.append((score, doc))
    scored.sort(key=lambda pair: (-pair[0], pair[1].id))
    return scored


def _qualification_filter(question: str) -> str | None:
    lowered = question.lower()
    for label, needles in (
        ("12th", ("12th", "twelfth", "intermediate")),
        ("10th", ("10th", "tenth", "matric")),
        ("8th", ("8th", "eighth")),
        ("graduate", ("graduate", "graduation", "bachelor", "degree")),
        ("diploma", ("diploma",)),
        ("ITI", ("iti",)),
        ("post graduate", ("post graduate", "postgraduate", "phd", "net")),
        ("B.Sc Nursing", ("nursing", "nurse")),
        ("B.Sc Agriculture", ("agriculture", "bsc agri")),
    ):
        if any(needle in lowered for needle in needles):
            return label
    return None


def answer(question: str) -> dict:
    """Return {answer, citations, refused, refusal_reason}."""
    question = (question or "").strip()
    if not question:
        return {"answer": "Ask me about a post or a rule and I will answer from the sample dataset.",
                "citations": [], "refused": False, "refusal_reason": ""}
    lowered = question.lower()
    for topic, label in NOT_COVERED.items():
        if topic in lowered:
            return {
                "answer": (f"I do not have {label} in this sample dataset. It covers posts, "
                           "qualifications, age, vacancies, last dates, and the rules on age "
                           "relaxation, domicile, fee, how to apply, physical standards and Punjabi."),
                "citations": [],
                "refused": True,
                "refusal_reason": "topic_not_in_dataset",
            }

    if not tokens(question):
        return {"answer": "That is too short to search on. Name a post, a department or a rule.",
                "citations": [], "refused": False, "refusal_reason": ""}

    scored = score_docs(question)
    wanted_qualification = _qualification_filter(question)
    if wanted_qualification:
        matching = [
            doc for doc in corpus()
            if doc.kind == "listing" and doc.fields.get("qualification") == wanted_qualification
        ]
        if matching:
            listing = matching[0]
            others = ", ".join(f"{d.title} [{d.id}]" for d in matching[1:4])
            text = (
                f"With a {wanted_qualification} qualification the dataset has {len(matching)} open post(s). "
                f"The largest is {listing.title} at the {listing.fields['department']} [{listing.id}]: "
                f"{listing.fields['vacancies']} vacancies, age {listing.fields['age']}, "
                f"last date {listing.fields['last_date']}. {listing.text}"
            )
            if others:
                text += f" Others at the same level: {others}."
            citations = [d.as_citation() for d in matching[:4]]
            return {"answer": text, "citations": citations, "refused": False, "refusal_reason": ""}

    for intent, doc_id in RULE_INTENTS:
        if intent in lowered:
            doc = next(d for d in corpus() if d.id == doc_id)
            return {"answer": f"{doc.title} [{doc.id}]: {doc.text}",
                    "citations": [doc.as_citation()], "refused": False, "refusal_reason": ""}

    if not scored or scored[0][0] < MIN_SCORE:
        best = scored[0][1].title if scored else None
        reason = "no_match" if not scored else "weak_match"
        hint = f" The closest thing I have is {best}, but it does not answer this." if best else ""
        return {
            "answer": ("I do not have a listing or rule in this sample dataset that covers that."
                       f"{hint} I can answer on posts (police, patwari, junior engineer, staff nurse, "
                       "clerk, agriculture officer, anganwadi, draftsman, professor, safai karamchari, "
                       "ward attendant) and on age relaxation, domicile, fee, how to apply, physical "
                       "standards and the Punjabi requirement."),
            "citations": [],
            "refused": True,
            "refusal_reason": reason,
        }

    top = [doc for score, doc in scored[:2] if score >= MIN_SCORE]
    parts = []
    for doc in top:
        if doc.kind == "listing":
            parts.append(
                f"{doc.title} at the {doc.fields['department']} [{doc.id}]: "
                f"{doc.fields['vacancies']} vacancies, qualification {doc.fields['qualification']}, "
                f"age {doc.fields['age']}, last date {doc.fields['last_date']}. {doc.text}"
            )
        else:
            parts.append(f"{doc.title} [{doc.id}]: {doc.text}")
    return {
        "answer": " ".join(parts),
        "citations": [doc.as_citation() for doc in top],
        "refused": False,
        "refusal_reason": "",
    }

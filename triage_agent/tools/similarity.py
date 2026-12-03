"""Deterministic text similarity between issues (no LLM), used to find duplicate candidates.

Uses TF-IDF + cosine similarity: words that appear in many issues (like "app" or "page")
count less than rare, specific words (like "password" or "ZeroDivisionError").
"""
import math
import re
from collections import Counter

from pydantic import BaseModel

STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "can", "do", "does", "doesn", "don", "for",
    "from", "get", "gets", "got", "have", "how", "i", "if", "in", "into", "is", "it", "its", "just",
    "me", "my", "no", "not", "of", "on", "only", "or", "our", "please", "so", "t", "that", "the",
    "then", "there", "this", "to", "very", "was", "we", "what", "when", "where", "which", "with",
    "yesterday", "you", "your", "now", "again", "all", "any", "some", "about", "after", "before",
    # Words that every Python stack trace contains, so they say nothing about the bug itself
    "traceback", "most", "recent", "call", "last", "file", "line", "py", "srv", "usr", "local", "lib",
}
WORD = re.compile(r"[a-z0-9_]+")


class SimilarIssue(BaseModel):
    number: int
    title: str
    state: str
    score: float                # 0.0 = nothing in common, 1.0 = identical wording
    shared_terms: list[str]     # the words that made them similar


def _stem(word: str) -> str:
    """Very small stemmer, so 'changing'/'changed'/'change' and 'logs'/'log' count as the same word."""
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def tokenize(text: str) -> list[str]:
    words = WORD.findall(text.lower().replace("log in", "login"))
    return [_stem(word) for word in words if word not in STOP_WORDS and len(word) > 1]


def _tf_idf(documents: dict[int, list[str]]) -> dict[int, dict[str, float]]:
    document_count = len(documents)
    containing = Counter(term for terms in documents.values() for term in set(terms))
    vectors = {}
    for key, terms in documents.items():
        counts = Counter(terms)
        vectors[key] = {
            term: (count / len(terms)) * (math.log((1 + document_count) / (1 + containing[term])) + 1)
            for term, count in counts.items()
        } if terms else {}
    return vectors


def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
    dot = sum(weight * b.get(term, 0.0) for term, weight in a.items())
    norm = math.sqrt(sum(w * w for w in a.values())) * math.sqrt(sum(w * w for w in b.values()))
    return dot / norm if norm else 0.0


def rank_similar(target_number: int, texts: dict[int, str], titles: dict[int, str],
                 states: dict[int, str], limit: int = 5) -> list[SimilarIssue]:
    """Rank all other issues by how similar their text is to the target issue."""
    documents = {number: tokenize(text) for number, text in texts.items()}
    vectors = _tf_idf(documents)
    target = vectors[target_number]

    results = []
    for number, vector in vectors.items():
        if number == target_number:
            continue
        score = _cosine(target, vector)
        shared = sorted(set(target) & set(vector), key=lambda term: -(target[term] * vector[term]))
        results.append(
            SimilarIssue(number=number, title=titles[number], state=states[number],
                         score=round(score, 3), shared_terms=shared[:8])
        )
    results.sort(key=lambda item: item.score, reverse=True)
    return results[:limit]

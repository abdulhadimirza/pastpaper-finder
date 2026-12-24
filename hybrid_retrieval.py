"""Subject independent candidate retrieval using tags, phrases and vectors."""
from __future__ import annotations

import re
from collections import defaultdict

STOP = frozenset("a an and are as at be by for from in is it of on or the to with".split())


def words(text: str) -> list[str]:
    return [word for word in re.findall(r"[^\W_]+", text.casefold()) if word not in STOP]


def semantic_matches(*, ids, vectors, queries, embed, top_k):
    """Return the top question IDs for each embedded query."""
    from retrieval import cosine

    semantic = []
    for vector in embed(documents=queries) if queries else []:
        vector = list(vector)
        scores = {i: cosine(left=vector, right=vectors[i]) for i in ids if i in vectors}
        semantic.append(sorted(scores, key=lambda i: (-scores[i], i))[:top_k])
    return semantic


def syllabus_matches(*, ids, questions, subtopic_ids):
    """Find questions with any requested syllabus subtopic."""
    tags = set(subtopic_ids)
    return [i for i in ids if tags.intersection(questions[i]["subtopics"])]


def contains_phrase(tokens, phrase):
    """Check for a contiguous phrase in one field."""
    n = len(phrase)
    return any(tuple(tokens[j:j+n]) == phrase for j in range(len(tokens)-n+1))


def phrase_matches(*, ids, questions, search_phrases):
    """Count matching phrases across question text, skills and solutions."""
    phrases = {tuple(words(p)) for p in search_phrases if len(words(p)) >= 2}
    lexical = {}
    for i in ids:
        q = questions[i]
        fields = [q["question_text"], *q["skills"], *q["solution_steps"]]
        count = 0
        for field in fields:
            tokens = words(field)
            for phrase in phrases:
                if contains_phrase(tokens, phrase):
                    count += 1
        if count:
            lexical[i] = count
    return lexical


def fuse_scores(*, semantic, lex_order, tagged, lexical):
    """Combine the best semantic rank, phrase rank and syllabus evidence."""
    scores: defaultdict[str, float] = defaultdict(float)
    for ranking in semantic:
        for rank, i in enumerate(ranking, 1):
            scores[i] = max(scores[i], 1 / (20 + rank))
    for rank, i in enumerate(lex_order, 1):
        scores[i] += 1 / (20 + rank)
    for i in tagged:
        if len(tagged) <= 20 or i in lexical or i in scores:
            scores[i] += 0.65 / 21
    return scores


def order_candidates(*, scores, tagged, lexical):
    """Prioritize narrow syllabus matches, then order by fused score."""
    order = sorted(scores, key=lambda i: (-scores[i], i))
    narrow = set(tagged) if len(tagged) <= 20 else set(tagged).intersection(lexical)
    reserved = [i for i in order if i in narrow]
    return reserved + [i for i in order if i not in narrow]


def find_hybrid_candidates(*, questions, vectors, plan, embed, top_k: int,
                           diagnostics: dict | None = None):
    """Collect and rank candidates from the three retrieval methods."""
    if top_k < 1:
        raise ValueError("top_k must be positive")
    if not questions:
        return []
    ids = sorted(questions)
    semantic = semantic_matches(ids=ids, vectors=vectors, queries=plan["queries"], embed=embed, top_k=top_k)
    tagged = syllabus_matches(ids=ids, questions=questions, subtopic_ids=plan["subtopic_ids"])
    lexical = phrase_matches(ids=ids, questions=questions, search_phrases=plan["phrases"])
    lex_order = sorted(lexical, key=lambda i: (-lexical[i], i))
    scores = fuse_scores(semantic=semantic, lex_order=lex_order, tagged=tagged, lexical=lexical)
    selected = order_candidates(scores=scores, tagged=tagged, lexical=lexical)
    if diagnostics is not None:
        diagnostics.update(semantic=semantic, tagged=tagged, lexical=lex_order, selected=selected)
    return [questions[i] for i in selected]

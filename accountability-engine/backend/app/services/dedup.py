"""TF-IDF based duplicate commitment detection."""

import logging
import re

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.models.entities import Commitment

logger = logging.getLogger(__name__)

_STOP_WORDS = [
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "will", "be", "is", "are", "was", "were",
    "have", "has", "had", "do", "does", "did", "i", "you", "he", "she",
    "it", "we", "they", "that", "this", "those", "these",
]


def _normalize(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def find_duplicate_pairs(
    commitments: list[Commitment],
    threshold: float = 0.82,
) -> list[tuple[Commitment, Commitment]]:
    """Return pairs of commitments whose descriptions are near-duplicate.

    Covers both same-owner pairs (per-person dedup) and cross-owner pairs
    (shared task detection). Callers distinguish the two cases via owner_id.
    """
    if len(commitments) < 2:
        return []

    texts = [_normalize(c.description) for c in commitments]

    try:
        vectorizer = TfidfVectorizer(stop_words=_STOP_WORDS, min_df=1, ngram_range=(1, 2))
        matrix = vectorizer.fit_transform(texts)
    except ValueError:
        logger.warning("TF-IDF vectorizer failed — possibly all stop words. Skipping dedup.")
        return []

    sim: np.ndarray = cosine_similarity(matrix)

    pairs: list[tuple[Commitment, Commitment]] = []
    seen: set[frozenset[int]] = set()

    for i in range(len(commitments)):
        for j in range(i + 1, len(commitments)):
            key = frozenset((i, j))
            if key in seen:
                continue
            seen.add(key)

            score: float = float(sim[i, j])
            if score < threshold:
                continue

            a, b = commitments[i], commitments[j]
            same_owner = a.owner_id is not None and a.owner_id == b.owner_id
            logger.info(
                "Duplicate detected: score=%.3f same_owner=%s a=%s b=%s",
                score,
                same_owner,
                a.description[:60],
                b.description[:60],
            )
            pairs.append((a, b))

    return pairs


def find_duplicates_for_new(
    new_commitments: list[Commitment],
    existing_commitments: list[Commitment],
    threshold: float = 0.82,
) -> list[tuple[Commitment, Commitment]]:
    """Find duplicates between a set of new commitments and existing ones.

    Returns pairs (existing, new) for any near-duplicate pair, including
    same-owner pairs. Callers use owner_id to decide merge strategy.
    """
    if not new_commitments or not existing_commitments:
        return []

    all_commitments = existing_commitments + new_commitments
    pairs = find_duplicate_pairs(all_commitments, threshold)

    existing_ids = {c.id for c in existing_commitments}
    new_ids = {c.id for c in new_commitments}

    cross_pairs: list[tuple[Commitment, Commitment]] = []
    for a, b in pairs:
        if a.id in existing_ids and b.id in new_ids:
            cross_pairs.append((a, b))
        elif b.id in existing_ids and a.id in new_ids:
            cross_pairs.append((b, a))

    return cross_pairs

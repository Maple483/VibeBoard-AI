import numpy as np

from ..artwork.metadata import ART_STYLES, SUBJECTS, concepts, words
from ..artwork.search import singular
from ..image_ai.vectors import cosine_scores

SUGGESTION_LIMIT = 3
MIN_RELEVANCE = 0.22
VISUAL_FLOOR = 0.55
STOP_WORDS = {"a", "an", "and", "art", "board", "collection", "for", "idea", "inspiration", "my", "of", "reference", "the"}
NAME_CONCEPTS = {**SUBJECTS, **ART_STYLES}


def terms(text):
    return {term for word in words(text) if (term := ("sketch" if word == "sketches" else singular(word))) not in STOP_WORDS}


def suggest_boards(artwork, boards, members, embeddings):
    styles, subjects = set(artwork["styles"]), set(artwork["subjects"])
    name_terms = terms(" ".join((artwork["title"], artwork["category"], *styles, *subjects)))
    reference = embeddings.get(artwork["id"])
    suggestions = []
    for board in boards:
        if board["already_saved"]:
            continue
        signals = []
        name = terms(board["name"])
        name_concepts = set(concepts(board["name"], NAME_CONCEPTS))
        named_match = (name_concepts & (styles | subjects)) or (name & name_terms)
        if named_match:
            label = sorted(named_match)[0]
            signals.append((0.32, f'Its name matches “{label}”.'))
        subject_matches = set()
        style_matches = set()
        vectors = []
        for member in members.get(board["id"], ()):
            subject_matches.update(subjects.intersection(member["subjects"]))
            style_matches.update(styles.intersection(member["styles"]))
            vector = embeddings.get(member["id"])
            if vector is not None:
                vectors.append(vector)
        if subject_matches:
            label = sorted(subject_matches)[0]
            signals.append((0.32, f'Contains artwork with the same subject, “{label}”.'))
        if style_matches:
            label = sorted(style_matches)[0]
            signals.append((0.24, f'Contains artwork in the same style, “{label}”.'))
        if reference is not None and vectors:
            similarity = float(np.max(cosine_scores(np.stack(vectors), reference)))
            if similarity >= VISUAL_FLOOR:
                signals.append((0.24 + 0.5 * (similarity - VISUAL_FLOOR), "Contains visually similar artwork."))
        score = sum(value for value, _ in signals)
        if score >= MIN_RELEVANCE:
            explanation = " ".join(reason for _, reason in sorted(signals, key=lambda signal: -signal[0])[:2])
            suggestions.append((score, {**board, "explanation": explanation}))
    suggestions.sort(key=lambda item: (-item[0], item[1]["name"].casefold(), item[1]["id"]))
    return [board for _, board in suggestions[:SUGGESTION_LIMIT]]

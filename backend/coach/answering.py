"""Follow-up retrieval and trustworthy answers without a vision provider."""
import re

from .embeddings import terms

COLOUR = re.compile(r"\b(colou?rs?|palette|hex|rgb)\b", re.I)
DESCRIPTION = re.compile(r"\b(what|which|list|show|name|present|see)\b", re.I)
RECREATE = re.compile(r"\b(recreate|match|mix|make|produce|achieve)\b", re.I)
FOLLOW_UP = re.compile(
    r"^(and\b|what about\b|can you\b.*\b(that|it|more)\b|how (?:can|do) i\b.*\b(that|it)\b)", re.I
)


def needs_context(question):
    return not terms(question) or FOLLOW_UP.search(question.strip()) or re.search(r"\b(?:step|part)\s+\d+\b", question, re.I)


def retrieval_question(question, history):
    # Keep the most recent topic through several short follow-ups.
    if history and needs_context(question):
        topic = next((prior for prior in reversed(history) if not needs_context(prior)), history[-1])
        return f"{topic} {question}"
    return question


def palette_question(question):
    return bool(COLOUR.search(question) and DESCRIPTION.search(question) and not RECREATE.search(question))


def offline_answer(question, analysis, sources):
    if palette_question(question):
        swatches = ", ".join(item["hex"] for item in analysis["palette"])
        return {
            "explanation": f"The prominent sampled colours are {swatches}. "
                           "These values describe pixels in the stored image.",
            "materials": [], "steps": [], "source_ids": [],
        }
    if not sources:
        return {
            "explanation": "The Coach library has insufficient evidence for this question. Ask about sketch shading, "
                           "line work, architectural perspective, or colours in the selected region.",
            "materials": [], "steps": [], "source_ids": [],
        }

    source = sources[0]
    paragraphs = source["text"].split("\n\n", 1)
    materials = re.search(r"^Materials: (.+)$", source["text"], re.M)
    steps = re.findall(r"^\d+\. (.+)$", source["text"], re.M)
    return {
        "explanation": paragraphs[0],
        "materials": materials[1].rstrip(".").split(", ") if materials else [],
        "steps": steps,
        "source_ids": [source["id"]],
    }

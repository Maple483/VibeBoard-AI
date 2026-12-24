import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Video:
    video_id: str
    title: str
    channel: str
    thumbnail_url: str
    description: str = ""


MEDIUMS = {
    "watercolor": ("watercolor", "watercolour"),
    "pencil": ("pencil", "graphite"),
    "digital art": ("digital art", "digital illustration", "digital painting", "procreate", "photoshop"),
    "acrylic": ("acrylic",),
    "oil painting": ("oil painting", "oils"),
    "ink": ("ink", "ink wash", "fountain pen"),
    "markers": ("marker", "markers"),
    "gouache": ("gouache",),
}
TECHNIQUES = {
    "shading": ("shading", "shaded", "light and shadow", "tonal values"),
    "perspective": ("perspective", "vanishing point"),
    "wet-on-wet": ("wet on wet",),
    "layering": ("layering", "glazing", "layers"),
    "line and wash": ("line and wash", "line ink wash", "ink wash"),
    "color mixing": ("color mixing", "colour mixing"),
}
SUBJECTS = {
    "mountain landscape": ("mountain", "mountains", "mountainous", "alpine", "ridgeline", "treeline"),
    "forest": ("forest", "trees", "woods", "boardwalk"),
    "lake": ("lake", "shoreline", "reflections", "waterfront"),
    "night sky": ("night sky", "starry sky", "stars", "galaxy", "cosmic", "stardust", "moon", "space"),
    "cityscape": ("city", "cityscape", "street scene", "skyline", "urban", "crossing"),
    "interior": ("interior", "interiors", "living room", "room", "cafe interior"),
    "coffee": ("coffee", "cafe", "cafes", "espresso", "latte"),
    "fashion": ("fashion", "outfit", "clothing", "garment", "street style"),
    "portrait": ("portrait", "face", "facial"),
    "landscape": ("landscape", "landscapes", "scenery", "horizon", "nature"),
    "still life": ("still life",),
}
STYLES = {
    "cyberpunk": ("cyberpunk", "neon", "neon lit"),
    "concept art": ("concept art", "environment design"),
    "urban sketching": ("urban sketching", "urban sketch"),
    "minimalism": ("minimalism", "minimalist"),
    "realism": ("realism", "realistic"),
    "black and white": ("black and white", "monochrome"),
}
CATEGORY_SUBJECT = {
    "nature": "landscape", "space": "night sky", "cyberpunk": "cityscape",
    "luxury interiors": "interior", "cozy cafes": "coffee", "fashion": "fashion",
}


def words(text):
    return re.findall(r"[a-z0-9]+", text.casefold().replace("é", "e"))


def concepts(text, vocabulary):
    haystack = " " + " ".join(words(text)) + " "
    return tuple(label for label, aliases in vocabulary.items()
                 if any(" " + " ".join(words(alias)) + " " in haystack for alias in aliases))


@dataclass(frozen=True)
class Artwork:
    mediums: tuple
    techniques: tuple
    subjects: tuple
    styles: tuple

    def search_terms(self):
        return tuple(group[0] for group in (self.mediums, self.techniques, self.subjects, self.styles) if group)[:3]


def describe_artwork(image, tags):
    title = image["title"]
    medium = image["medium"]
    category = " ".join(words(image["category"]))
    tag_text = " ".join(tags[:2])
    # Explicit catalog metadata takes priority over suggestions from CLIP.
    mediums = concepts(medium, MEDIUMS) or concepts(title, MEDIUMS)
    if not mediums and medium.casefold() != "photography":
        mediums = concepts(tag_text, MEDIUMS)
    subjects = concepts(title, SUBJECTS) or concepts(tag_text, SUBJECTS)
    if not subjects and category in CATEGORY_SUBJECT:
        subjects = (CATEGORY_SUBJECT[category],)
    return Artwork(
        mediums,
        concepts(title, TECHNIQUES) or concepts(tag_text, TECHNIQUES),
        subjects,
        concepts(f"{title} {medium} {category}", STYLES) or concepts(tag_text, STYLES),
    )


def match_explanation(terms):
    if len(terms) == 1:
        return terms[0] + "."
    return ", ".join(terms[:-1]) + " and " + terms[-1] + "."


def rank_curated(artwork, videos):
    ranked = []
    for video in videos:
        text = f"{video.title} {video.description}"
        medium = tuple(x for x in artwork.mediums if x in concepts(text, MEDIUMS))
        technique = tuple(x for x in artwork.techniques if x in concepts(text, TECHNIQUES))
        subject = tuple(x for x in artwork.subjects if x in concepts(text, SUBJECTS))
        style = tuple(x for x in artwork.styles if x in concepts(text, STYLES))
        if artwork.mediums and not medium:
            continue
        if artwork.subjects and not (subject or technique):
            continue
        if not (medium or technique or subject):
            continue
        score = 6 * bool(medium) + 4 * bool(technique) + 3 * bool(subject) + 2 * bool(style)
        terms = tuple(dict.fromkeys(medium + technique + subject + style))[:3]
        ranked.append((score, video, "Matches " + match_explanation(terms)))
    ranked.sort(key=lambda item: -item[0])
    return [(video, explanation) for _, video, explanation in ranked[:3]]

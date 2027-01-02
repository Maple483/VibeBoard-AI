import re
from dataclasses import dataclass

from ..artwork.metadata import CATEGORY_SUBJECT, DISCOVERY_STYLES, LEGACY_DISCOVERY_STYLES, PHOTO_MEDIA, SUBJECTS, combine, concepts, words


@dataclass(frozen=True)
class Video:
    video_id: str
    title: str
    channel: str
    thumbnail_url: str
    description: str = ""


MEDIUMS = {
    "watercolor": ("watercolor", "watercolour", "aquarelle"),
    "pencil": ("pencil", "graphite"),
    "digital art": ("digital art", "digital illustration", "digital painting", "procreate", "photoshop"),
    "acrylic": ("acrylic",),
    "oil painting": ("oil painting", "oil paint", "oil on", "oils"),
    "ink": ("ink", "ink wash", "fountain pen", "pen and ink"),
    "markers": ("marker", "markers"),
    "gouache": ("gouache",),
    "charcoal": ("charcoal",),
    "oil pastel": ("oil pastel", "oil pastels"),
    "pastel": ("pastel", "pastels"),
    "printmaking": ("printmaking", "woodcut", "woodblock", "etching", "engraving", "lithograph"),
}
TECHNIQUES = {
    "shading": ("shading", "shaded", "light and shadow", "tonal values"),
    "perspective": ("perspective", "vanishing point"),
    "wet-on-wet": ("wet on wet",),
    "layering": ("layering", "glazing", "layers"),
    "line and wash": ("line and wash", "line ink wash", "ink wash"),
    "color mixing": ("color mixing", "colour mixing"),
    "blending": ("blending", "blend", "gradients"),
    "radial symmetry": ("radial symmetry", "radial pattern", "radial design"),
    "impasto": ("impasto", "palette knife"),
}
TUTORIAL_STYLES = {**LEGACY_DISCOVERY_STYLES, **{
    name: aliases for name, aliases in DISCOVERY_STYLES.items() if name not in ("Watercolor", "Mandala")
}}
STYLES = {
    **{name.casefold(): aliases for name, aliases in TUTORIAL_STYLES.items()},
    "architectural drawing": (*TUTORIAL_STYLES["Architectural Drawing"], "perspective"),
    "sketching": (*DISCOVERY_STYLES["Sketching"], "pencil sketch", "draw with pencil"),
    "mandala": ("mandala", "mandalas"),
    "cyberpunk": ("cyberpunk", "neon", "neon lit"),
    "concept art": ("concept art", "environment design"),
    "urban sketching": ("urban sketching", "urban sketch"),
    "minimalism": ("minimalism", "minimalist"),
    "realism": ("realism", "realistic"),
    "impressionism": ("impressionism", "impressionist"),
    "black and white": ("black and white", "monochrome"),
}
DETAILS = {
    "snow": ("snow", "snowy", "snow covered", "winter"),
    "sunset": ("sunset", "dusk", "golden hour"),
    "mist": ("mist", "misty", "fog", "foggy"),
    "night": ("night", "after dark", "midnight", "nocturne"),
}
STYLE_MEDIUM = {
    "Pencil Sketch": "pencil", "Oil Pastel": "oil pastel", "Watercolor": "watercolor",
    "Acrylic": "acrylic", "Digital Art": "digital art",
}
GUIDANCE = re.compile(
    r"\b(tutorial|step by step|how to|for beginners|process|demo|demonstration|paint with me|lesson|techniques?)\b"
)


def named_mediums(text):
    named = concepts(text, MEDIUMS)
    return tuple(term for term in named if term != "pastel" or "oil pastel" not in named)


def precise(subjects):
    return tuple(term for term in subjects if term != "landscape") or subjects


@dataclass(frozen=True)
class Artwork:
    mediums: tuple
    techniques: tuple
    subjects: tuple
    styles: tuple
    required_subjects: tuple
    details: tuple
    required_style: str = ""

    def search_terms(self):
        return combine(self.mediums[:1], self.techniques[:1], self.required_subjects[:2],
                       (self.required_style,) if self.required_style else self.styles[:1], self.details[:1])


def describe_artwork(image, tags):
    title, medium = image["title"], image["medium"]
    category = " ".join(words(image["category"]))
    structured_styles = image.get("styles", ())
    tag_text = " ".join(tags[:3])
    metadata = " ".join((title, medium, *image.get("tags", ())))
    photograph = concepts(medium, {"photo": PHOTO_MEDIA})
    mediums = named_mediums(medium) or tuple(STYLE_MEDIUM[style] for style in structured_styles if style in STYLE_MEDIUM)
    if not mediums and not photograph:
        mediums = named_mediums(title)
        if not mediums and not medium.strip():
            mediums = named_mediums(tag_text)

    primary = precise(concepts(title, SUBJECTS))
    declared = precise(tuple(image.get("subjects", ())))
    extra = precise(concepts(tag_text, SUBJECTS))
    fallback = (CATEGORY_SUBJECT[category],) if category in CATEGORY_SUBJECT else ()
    # CLIP can refine a broad subject. The artwork's recorded subject takes precedence.
    required = declared if declared and declared != ("landscape",) else primary or declared or fallback
    if {"cat", "dog", "bird", "rabbit"}.intersection(required):
        required = tuple(subject for subject in required if subject != "animals")
    if required in ((), ("landscape",)) and extra:
        required = extra
    styles = combine(concepts(f"{metadata} {category}", STYLES), concepts(tag_text, STYLES))
    required_style = ""
    if "Mandala" in structured_styles or "mandala" in concepts(title, STYLES):
        required_style = "mandala"
    if not required_style and "digital art" in mediums and "cyberpunk" in concepts(metadata, STYLES):
        required_style = "cyberpunk"
    if not required_style:
        priority = ("Manga", "Cartoon", "Doodling", "Pop Art", "Architectural Drawing", "Fashion", "Line Art", "Sketching")
        required_style = next((style.casefold() for style in priority if style in structured_styles), "")
        if required_style == "sketching" and "Pencil Sketch" in structured_styles and "sketching" not in concepts(metadata, STYLES):
            required_style = ""
    if not required_style and "pencil" in mediums:
        styles = tuple(style for style in styles if style != "sketching")
    return Artwork(
        mediums, combine(concepts(metadata, TECHNIQUES), concepts(tag_text, TECHNIQUES)),
        combine(required, declared, extra), styles, required,
        combine(concepts(title, DETAILS), concepts(tag_text, DETAILS)), required_style,
    )


def match_explanation(terms):
    if len(terms) == 1:
        return terms[0] + "."
    return ", ".join(terms[:-1]) + " and " + terms[-1] + "."


def match_traits(artwork, video, *, related=False):
    text = f"{video.title} {video.description}"
    video_medium = named_mediums(video.title) or named_mediums(text)
    video_subjects = concepts(text, SUBJECTS)
    video_styles = concepts(text, STYLES)
    title_subjects = precise(concepts(video.title, SUBJECTS))
    if (artwork.required_subjects and artwork.required_subjects != ("landscape",)
            and title_subjects and title_subjects != ("landscape",)
            and not set(title_subjects).intersection(artwork.required_subjects)):
        return None
    medium = tuple(term for term in artwork.mediums if term in video_medium)
    subject = tuple(term for term in artwork.required_subjects if term in video_subjects)
    discovery_style = artwork.required_style in {style.casefold() for style in TUTORIAL_STYLES}
    specific_medium = {"watercolor", "oil pastel", "pastel", "oil painting", "acrylic", "gouache"}
    if artwork.mediums and not medium and (not discovery_style or specific_medium.intersection(artwork.mediums)):
        return None
    if artwork.required_style and artwork.required_style not in video_styles:
        return None
    if related:
        if discovery_style or not (medium or artwork.required_style) or subject:
            return None
    elif not subject:
        return None
    technique = tuple(term for term in artwork.techniques if term in concepts(text, TECHNIQUES))
    style = tuple(term for term in artwork.styles if term in video_styles)
    detail = tuple(term for term in artwork.details if term in concepts(text, DETAILS))
    if not (medium or subject or technique or style):
        return None
    secondary = set(artwork.subjects) & set(video_subjects) - set(subject)
    score = 9 * len(subject) + 5 * len(set(title_subjects) & set(subject))
    score += 7 * bool(medium) + 4 * len(technique) + 3 * len(style) + 2 * len(detail) + len(secondary)
    return score, combine(medium, technique, subject, style, detail)[:3]


def rank_curated(artwork, videos, *, related=False):
    ranked = []
    for video in videos:
        match = match_traits(artwork, video, related=related)
        if match:
            score, terms = match
            prefix = "Techniques for " if related else "Matches "
            ranked.append((score, video, prefix + match_explanation(terms)))
    ranked.sort(key=lambda item: -item[0])
    return distinct((video, reason) for _, video, reason in ranked)


def distinct(matches):
    unique = {}
    for video, reason in matches:
        unique.setdefault(video.video_id, (video, reason))
        if len(unique) == 3:
            break
    return list(unique.values())


def filter_live(artwork, videos, *, related=False):
    if not videos:
        return []
    explanation = "Searched YouTube for " + match_explanation(artwork.search_terms())
    return distinct(
        (video, explanation) for video in videos
        if match_traits(artwork, video, related=related)
        and GUIDANCE.search(" ".join(words(f"{video.title} {video.description}")))
    )

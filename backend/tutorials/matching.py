import re
import unicodedata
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
    "oil painting": ("oil painting", "oil paint", "oil on", "oils"),
    "ink": ("ink", "ink wash", "fountain pen", "pen and ink"),
    "markers": ("marker", "markers"),
    "gouache": ("gouache",),
    "charcoal": ("charcoal",),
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
    "impasto": ("impasto", "palette knife"),
}
SUBJECTS = {
    "mountain landscape": ("mountain", "mountains", "mountainous", "alpine", "ridgeline", "treeline"),
    "forest": ("forest", "trees", "woods", "boardwalk"),
    "lake": ("lake", "lakes", "shoreline", "reflections", "waterfront"),
    "river": ("river", "riverbank", "stream"),
    "night sky": ("night sky", "starry sky", "stars", "galaxy", "cosmic", "stardust", "moon", "space"),
    "cityscape": ("city", "cityscape", "street scene", "skyline", "urban", "crossing"),
    "interior": ("interior", "interiors", "living room", "room", "cafe interior"),
    "architecture": ("architecture", "architectural", "building", "buildings", "temple", "cathedral"),
    "coffee": ("coffee", "cafe", "cafes", "espresso", "latte"),
    "fashion": ("fashion", "outfit", "clothing", "garment", "street style"),
    "portrait": ("portrait", "portraits", "face", "facial", "head of"),
    "flowers": ("flower", "flowers", "floral", "bouquet", "roses", "tulips"),
    "seascape": ("seascape", "ocean", "sea", "coast", "sailing", "ships"),
    "landscape": ("landscape", "landscapes", "scenery", "horizon", "nature"),
    "still life": ("still life",),
}
STYLES = {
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
CATEGORY_SUBJECT = {
    "nature": "landscape", "space": "night sky", "cyberpunk": "cityscape",
    "luxury interiors": "interior", "cozy cafes": "coffee", "fashion": "fashion",
    "portraits": "portrait", "still life": "still life", "architecture": "architecture",
}


def words(text):
    ascii_text = unicodedata.normalize("NFKD", text.casefold()).encode("ascii", "ignore").decode()
    return re.findall(r"[a-z0-9]+", ascii_text)


def concepts(text, vocabulary):
    haystack = " " + " ".join(words(text)) + " "
    return tuple(label for label, aliases in vocabulary.items()
                 if any(" " + " ".join(words(alias)) + " " in haystack for alias in aliases))


def combine(*groups):
    return tuple(dict.fromkeys(term for group in groups for term in group))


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

    def search_terms(self):
        return combine(self.mediums[:1], self.techniques[:1], self.required_subjects[:2],
                       self.styles[:1], self.details[:1])


def describe_artwork(image, tags):
    title, medium = image["title"], image["medium"]
    category = " ".join(words(image["category"]))
    tag_text = " ".join(tags[:3])
    mediums = concepts(medium, MEDIUMS) or concepts(title, MEDIUMS)
    if not mediums and medium.casefold() != "photography":
        mediums = concepts(tag_text, MEDIUMS)

    primary = precise(concepts(title, SUBJECTS))
    extra = precise(concepts(tag_text, SUBJECTS))
    fallback = (CATEGORY_SUBJECT[category],) if category in CATEGORY_SUBJECT else ()
    # Explicit subjects stay authoritative; CLIP can refine a general landscape
    # and contribute secondary evidence without widening a precise subject.
    required = primary if primary and primary != ("landscape",) else extra or primary or fallback
    return Artwork(
        mediums, combine(concepts(f"{title} {medium}", TECHNIQUES), concepts(tag_text, TECHNIQUES)),
        combine(required, extra, primary), combine(concepts(f"{title} {medium} {category}", STYLES), concepts(tag_text, STYLES)),
        required, combine(concepts(title, DETAILS), concepts(tag_text, DETAILS)),
    )


def match_explanation(terms):
    if len(terms) == 1:
        return terms[0] + "."
    return ", ".join(terms[:-1]) + " and " + terms[-1] + "."


def match_traits(artwork, video):
    text = f"{video.title} {video.description}"
    title_medium = concepts(video.title, MEDIUMS)
    video_medium = title_medium or concepts(text, MEDIUMS)
    video_subjects = concepts(text, SUBJECTS)
    title_subjects = precise(concepts(video.title, SUBJECTS))
    if (artwork.required_subjects and artwork.required_subjects != ("landscape",)
            and title_subjects and title_subjects != ("landscape",)
            and not set(title_subjects).intersection(artwork.required_subjects)):
        return None
    medium = tuple(term for term in artwork.mediums if term in video_medium)
    subject = tuple(term for term in artwork.required_subjects if term in video_subjects)
    if artwork.mediums and not medium:
        return None
    if artwork.required_subjects and not subject:
        return None
    technique = tuple(term for term in artwork.techniques if term in concepts(text, TECHNIQUES))
    style = tuple(term for term in artwork.styles if term in concepts(text, STYLES))
    detail = tuple(term for term in artwork.details if term in concepts(text, DETAILS))
    if not (medium or subject or technique or (style and not artwork.required_subjects)):
        return None
    secondary = set(artwork.subjects) & set(video_subjects) - set(subject)
    score = 9 * len(subject) + 7 * bool(medium) + 4 * len(technique) + 3 * len(style) + 2 * len(detail) + len(secondary)
    return score, combine(medium, technique, subject, style, detail)[:3]


def rank_curated(artwork, videos):
    ranked = []
    for video in videos:
        match = match_traits(artwork, video)
        if match:
            score, terms = match
            ranked.append((score, video, "Matches " + match_explanation(terms)))
    ranked.sort(key=lambda item: -item[0])
    return distinct((video, reason) for _, video, reason in ranked)


def distinct(matches):
    unique = {}
    for video, reason in matches:
        unique.setdefault(video.video_id, (video, reason))
        if len(unique) == 3:
            break
    return list(unique.values())


def filter_live(artwork, videos):
    explanation = "Searched YouTube for " + match_explanation(artwork.search_terms())
    guidance = re.compile(r"\b(tutorial|step by step|how to|for beginners|process|demo|demonstration|paint with me|lesson)\b")
    return distinct(
        (video, explanation) for video in videos
        if match_traits(artwork, video) and guidance.search(" ".join(words(f"{video.title} {video.description}")))
    )

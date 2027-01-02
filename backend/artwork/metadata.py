import json
import re
import unicodedata

DISCOVERY_STYLES = {
    "Watercolor": ("watercolor", "watercolors", "watercolour", "watercolours", "aquarelle"),
    "Sketching": ("sketch", "sketching", "graphite", "pencil drawing"),
    "Line Art": ("line art", "line drawing", "contour drawing"),
    "Doodling": ("doodle", "doodles", "doodling"),
    "Manga": ("manga",),
    "Cartoon": ("cartoon", "comic drawing", "comic strip"),
    "Mandala": ("mandala", "mandalas"),
}
LEGACY_DISCOVERY_STYLES = {
    "Pop Art": ("pop art",),
    "Architectural Drawing": ("architectural drawing", "architectural sketch", "building perspective"),
    "Fashion": ("fashion illustration", "fashion drawing", "fashion plate", "fashion sketch", "croquis"),
}
ART_STYLES = {
    **DISCOVERY_STYLES,
    **LEGACY_DISCOVERY_STYLES,
    "Pencil Sketch": ("pencil", "graphite"),
    "Oil Pastel": ("oil pastel", "oil pastels"),
    "Acrylic": ("acrylic", "acrylics"),
    "Digital Art": ("digital art", "digital painting", "digital illustration", "computer generated illustration"),
}
PHOTO_MEDIA = ("photography", "photograph", "gelatin silver", "albumen print", "daguerreotype", "platinum print",
              "photographic", "stereograph")

SUBJECTS = {
    "cat": ("cat", "cats", "feline", "kitten", "kittens"),
    "dog": ("dog", "dogs", "puppy", "puppies"),
    "bird": ("bird", "birds", "sparrow", "songbird"),
    "rabbit": ("rabbit", "rabbits", "bunny"),
    "animals": ("animal", "animals", "wildlife", "pets"),
    "mountain landscape": ("mountain", "mountains", "mountainous", "alpine", "ridgeline", "treeline"),
    "forest": ("forest", "trees", "woods", "boardwalk"),
    "lake": ("lake", "lakes", "shoreline", "reflections", "waterfront"),
    "waterfall": ("waterfall", "waterfalls", "cascade"),
    "river": ("river", "riverbank", "stream"),
    "night sky": ("night sky", "starry sky", "stars", "galaxy", "cosmic", "stardust", "moon", "space"),
    "cityscape": ("city", "cityscape", "street scene", "skyline", "urban", "crossing"),
    "interior": ("interior", "interiors", "living room", "room", "cafe interior"),
    "architecture": ("architecture", "architectural", "building", "buildings", "temple", "cathedral"),
    "coffee": ("coffee", "cafe", "cafes", "espresso", "latte"),
    "dress": ("dress", "dresses", "gown", "gowns"),
    "fashion": ("fashion", "outfit", "clothing", "garment", "street style"),
    "portrait": ("portrait", "portraits", "face", "facial", "head of"),
    "flowers": ("flower", "flowers", "floral", "bouquet", "roses", "tulips"),
    "seascape": ("seascape", "ocean", "sea", "coast", "sailing", "ships"),
    "landscape": ("landscape", "landscapes", "scenery", "horizon", "nature"),
    "still life": ("still life",),
    "abstract pattern": ("abstract pattern", "abstract doodle", "doodle patterns"),
    "geometric pattern": ("geometric", "geometry", "radial", "symmetry"),
}
CATEGORY_SUBJECT = {
    "nature": "landscape", "space": "night sky", "cyberpunk": "cityscape",
    "luxury interiors": "interior", "cozy cafes": "coffee", "fashion": "fashion",
    "portraits": "portrait", "still life": "still life", "architecture": "architecture",
}


def words(text):
    folded = "".join(char for char in unicodedata.normalize("NFKD", text.casefold())
                     if not unicodedata.combining(char))
    return re.findall(r"[^\W_]+", folded)


def concepts(text, vocabulary):
    haystack = " " + " ".join(words(text)) + " "
    return tuple(label for label, aliases in vocabulary.items()
                 if any(" " + " ".join(words(alias)) + " " in haystack for alias in aliases))


def combine(*groups):
    return tuple(dict.fromkeys(term for group in groups for term in group))


def gallery_metadata(title, medium, category, *, styles=(), subjects=(), tags=()):
    photograph = bool(concepts(medium, {"photo": PHOTO_MEDIA}))
    style_mediums = {name: aliases for name, aliases in ART_STYLES.items() if name != "Mandala"}
    # Medium descriptions can mention watercolor as an effect on an oil or acrylic painting.
    if set(words(medium)) & {"oil", "oils", "acrylic", "acrylics"}:
        style_mediums.pop("Watercolor")
        styles = tuple(style for style in styles if style != "Watercolor")
    inferred = concepts(medium, style_mediums) + concepts(title + " " + medium, {"Mandala": ART_STYLES["Mandala"]})
    styles = () if photograph else combine((item for item in styles if item in ART_STYLES), inferred)
    if "Pencil Sketch" in styles:
        styles = combine(styles, ("Sketching",))
    subjects = combine(subjects, concepts(title, SUBJECTS))
    if "cat" in subjects:
        subjects = combine(subjects, ("animals",))
    if not subjects:
        fallback = CATEGORY_SUBJECT.get(" ".join(words(category)))
        subjects = (fallback,) if fallback else ()
    return tuple(json.dumps(values, ensure_ascii=False) for values in (styles, subjects, combine(tags, (category, medium))))

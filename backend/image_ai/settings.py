import json
from hashlib import sha256

MODEL_NAME = "openai/clip-vit-base-patch32"
MODEL_REVISION = "bfc19449bc6f18c54292b85378cbccc3ad91a24e"
EMBEDDING_DIM = 512

TAG_PROMPTS = (
    ("Mountain landscape", "an image of mountains and a natural landscape"),
    ("Forest scene", "an image of a forest with trees"),
    ("Water and reflections", "an image of water with reflections"),
    ("Nature photography", "a photograph of nature and the outdoors"),
    ("Night sky", "an image of stars and the night sky"),
    ("Outer space", "an image of planets, galaxies, or outer space"),
    ("Neon city", "a neon-lit city street at night"),
    ("Urban photography", "a photograph of a city skyline or street"),
    ("Cozy interior", "a cozy interior with warm light and comfortable furnishings"),
    ("Minimalist interior", "a minimalist interior with modern furniture"),
    ("Coffee and cafés", "a photograph of coffee or a cafe interior"),
    ("Fashion editorial", "a fashion editorial photograph showing a styled outfit"),
    ("Digital illustration", "a digital illustration with clearly drawn forms"),
    ("Watercolor painting", "a watercolor painting on paper with translucent washes"),
    ("Pencil sketch", "a graphite pencil sketch on paper"),
    ("Concept art", "concept art for a fictional world, environment, or character"),
    ("Landscape painting", "a handmade landscape painting of the natural world"),
    ("Still life", "a still life composition of arranged objects"),
    ("Portrait", "a portrait of a person"),
    ("Black and white", "a black and white monochrome image"),
)
TAG_COUNT = 4
TAG_SET_ID = sha256(json.dumps([TAG_PROMPTS, TAG_COUNT]).encode()).hexdigest()

from .matching import Video


def lesson(video_id, title, channel, topics):
    return Video(video_id, title, channel, f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg", topics)


# Direct watch links, titles, channels, and thumbnails checked using public
# YouTube video metadata on 2026-12-24. Topics are VibeBoard editorial annotations.
CURATED = (
    lesson("GcdM5WUzTl8", "Paint Calling Mountains | Landscape Watercolor Painting by Sarah Cray and Let's Make Art",
           "Let's Make Art", "watercolor mountain landscape, foreground layers and trees"),
    lesson("nWcLFnQ3lQM", "Let's Paint a Mountain Pathway 🏔 Watercolor Landscape Painting by Sarah Cray of Let's Make Art",
           "Let's Make Art", "watercolor mountain landscape and a path through nature"),
    lesson("ErSVWnPu2N4", "How to Draw a Tree and a Forest",
           "Circle Line Art School", "forest landscape drawing with pencil, trees and shading"),
    lesson("g7mejbrX4u4", "2.5 HOURS Mountain Lake Acrylic Painting | Full Step by Step Tutorial",
           "Acrylic Painting Techniques", "acrylic landscape painting of mountains and a lake"),
    lesson("0xJKrlCq1sU", "How to Paint a Galaxy Sky with Watercolor Paints by Sarah Cray from Let's Make Art",
           "Let's Make Art", "paint a watercolor galaxy night sky with stars"),
    lesson("PHR7T9N_jAY", "Constructing and Shading the Face",
           "Proko", "portrait construction, pencil drawing and shading"),
    lesson("qOojGBEsWQw", "How to Draw a Room in 1-Point Perspective for Beginners",
           "Circle Line Art School", "one-point perspective drawing of a room interior"),
    lesson("8OXxrVBQAzs", "How to paint - Coffee Cup in watercolor - Line & Ink Wash",
           "Rae Campbell", "watercolor and ink wash coffee cup still life"),
    lesson("doqVY1925uA", "WATERCOLOR COFFEE TUTORIAL",
           "Rae Campbell", "watercolor coffee cup still life"),
    lesson("jaBXI1L9F-w", "Urban Sketching for Beginners | Step-by-Step Watercolour & Fountain Pen Tutorial",
           "Doug's Sketching School", "city street urban sketching in watercolor and ink"),
    lesson("b9qrj0MXFSg", "How to draw a Fashion Illustration | Step by step | Basic Croquis in front Pose | 9 Heads",
           "KalaaCurry", "fashion drawing, figure proportions and croquis"),
    lesson("J8ybIG-6qLY", "✍🏼HOW TO DRAW FASHION FIGURE: step-by-step tutorial, fashion sketching for beginners",
           "schoolofsketching", "fashion sketching for beginners"),
    lesson("At18-_iIWnU", "Pintura al Oleo Paso a Paso | Como Pintar Manzanas Realistas al Oleo 1/2",
           "Arte Vivo y Divertido", "Oil painting still life of realistic apples; Spanish instruction"),
    lesson("gQU-zBHSfKI", "Learn how to paint a portrait in oil paint. Full & Free tutorial. By Ben Lustenhouwer",
           "Ben Lustenhouwer", "Oil painting portrait and face shading"),
    lesson("JcvmYzLWaeI", "#84 Green Trees (Watercolor Landscape Tutorial)",
           "Watercolor Online with Michael Solovyev", "Watercolor forest and green trees landscape"),
    lesson("o-IPjm6IsyE", "Shading a Portrait with only ONE PENCIL [in-depth tutorial]",
           "Jescia Hopper", "Graphite pencil portrait drawing and shading"),
    lesson("hdUUoCmhOks", "Painting a Mountain Landscape in Oils | Full Tutorial | MazArt Academy",
           "MazArt by Marion Dutton", "Oil painting of a mountain landscape"),
    lesson("nhEij_QPHT8", "Digital Art Night City | Neon City Digital Art | #sansdigitalpaintings #howrahbridge #kolkata",
           "Sansdigitalpaintings", "neon cityscape digital art process"),
    # Public YouTube metadata also verified for these additions.
    lesson("GYd43msja6Q", "How to Draw Mountains Landscape with Oil Pastel for Beginners Step by Step Easy",
           "LenaR Art", "oil pastel mountain landscape tutorial"),
    lesson("sGuFQ_7zKUQ", "Beginners Mountain Landscape Drawing with Oil Pastel",
           "Paint Academy", "oil pastel mountain landscape tutorial"),
    lesson("qjXyrPq3nOc", "How to draw Mandala for Beginners | Easy Mandala Drawing Step-by-Step  | Flower Mandala #vanithaarts",
           "Vanitha Arts", "floral mandala drawing with repeating patterns"),
    lesson("vxncxgXUStw", "How to Blend Oil Pastels using 4 techniques | Tips and Tricks for beginners | Mungyo Oil Pastels",
           "She'z ART", "oil pastel blending techniques and smooth gradients"),
)

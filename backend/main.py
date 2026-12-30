import asyncio
import os
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI

from .database import initialize
from .identity import identify_local_profile
from .routes import coach, community, gallery, image_ai, images, moodboards, recommendations, tutorials
from .tutorials.youtube import YouTubeSearch
from .two_tower.features import DEFAULT_CHECKPOINT
from .two_tower.serving import LearnedRecommender


async def prune_tutorial_cache(search):
    while True:
        await asyncio.sleep(60 * 60)
        await asyncio.to_thread(search.cache.prune)


@asynccontextmanager
async def lifespan(app):
    initialize()
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    search = YouTubeSearch(os.getenv("YOUTUBE_API_KEY"))
    app.state.youtube_search = search
    app.state.gallery_sessions = gallery.GallerySessions()
    app.state.learned_recommender = LearnedRecommender(os.getenv("VIBEBOARD_MODEL_PATH") or DEFAULT_CHECKPOINT)
    cleanup = asyncio.create_task(prune_tutorial_cache(search)) if search.configured else None
    try:
        yield
    finally:
        if cleanup:
            cleanup.cancel()
            with suppress(asyncio.CancelledError):
                await cleanup


app = FastAPI(title="VibeBoard AI", lifespan=lifespan)
app.middleware("http")(identify_local_profile)
app.include_router(gallery.router, prefix="/api", tags=["Style galleries"])
app.include_router(images.router, prefix="/api", tags=["Images and interests"])
app.include_router(image_ai.router, prefix="/api", tags=["Image understanding"])
app.include_router(moodboards.router, prefix="/api", tags=["Moodboards"])
app.include_router(tutorials.router, prefix="/api", tags=["Tutorials"])
app.include_router(coach.router, prefix="/api", tags=["Art Coach"])
app.include_router(recommendations.router, prefix="/api", tags=["Recommendations"])
app.include_router(community.router, prefix="/api", tags=["Community artwork"])

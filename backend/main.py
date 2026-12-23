from contextlib import asynccontextmanager

from fastapi import FastAPI

from .database import initialize
from .routes import image_ai, images, moodboards


@asynccontextmanager
async def lifespan(app):
    initialize()
    yield


app = FastAPI(title="VibeBoard AI", lifespan=lifespan)
app.include_router(images.router, prefix="/api", tags=["Images and interests"])
app.include_router(image_ai.router, prefix="/api", tags=["Image understanding"])
app.include_router(moodboards.router, prefix="/api", tags=["Moodboards"])

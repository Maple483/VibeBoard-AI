from contextlib import asynccontextmanager

from fastapi import FastAPI

from .database import initialize
from .routes import images, moodboards


@asynccontextmanager
async def lifespan(app):
    initialize()
    yield


app = FastAPI(title="VibeBoard AI", lifespan=lifespan)
app.include_router(images.router, prefix="/api", tags=["Images and interests"])
app.include_router(moodboards.router, prefix="/api", tags=["Moodboards"])

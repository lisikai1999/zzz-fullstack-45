from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import logging

from .app.database import get_db, close_db
from .app.api.rooms import router as rooms_router
from .app.api.signaling import router as signaling_router
from .app.api.stats import router as stats_router

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await get_db()
    yield
    await close_db()


app = FastAPI(title="WebRTC SFU", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(rooms_router)
app.include_router(signaling_router)
app.include_router(stats_router)


@app.get("/health")
async def health():
    return {"status": "ok"}

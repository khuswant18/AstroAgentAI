"""FastAPI application entry point for AstroAgent."""

import asyncio
import os
import logging
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

# Verify required env vars
REQUIRED_ENV_VARS = [
    "GROQ_API_KEY",
    "FRONTEND_ORIGIN",
    "DATABASE_URL",
]
for var in REQUIRED_ENV_VARS:
    if not os.getenv(var):
        raise ValueError(f"Missing required environment variable: {var}")

# Configure logging
log_level = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=getattr(logging, log_level, logging.INFO),
    format="%(asctime)s | %(name)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger("astroagent")


import aiosqlite
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from agent.graph import build_graph
from agent.vectorstore import get_vector_store
import api.routes as routes

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan — connect to ChromaDB and initialize checkpointer."""
    logger.info("AstroAgent starting up...")

    # Open the knowledge base now (filling it if empty) so the first
    # knowledge question doesn't pay for loading the embedding model.
    try:
        await asyncio.to_thread(get_vector_store)
    except Exception:
        logger.exception("Knowledge base failed to load; knowledge_lookup will retry on first use")

    # Initialize checkpointer and compile graph
    db_url = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./astroagent.db")
    db_path = db_url.replace("sqlite+aiosqlite:///", "")
    conn = await aiosqlite.connect(db_path)
    checkpointer = AsyncSqliteSaver(conn)
    await checkpointer.setup()
    
    routes.graph = build_graph().compile(checkpointer=checkpointer)

    logger.info("AstroAgent ready.")
    yield
    await conn.close()
    logger.info("AstroAgent shutting down.")


app = FastAPI(
    title="AstroAgent API",
    description="Agentic AI astrology companion — Aradhana",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware — extremely permissive for portfolio deployment
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

# Mount routes
from api.routes import router  # noqa: E402
app.include_router(router)

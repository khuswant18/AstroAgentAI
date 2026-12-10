"""Local ChromaDB vector store for the astrology knowledge base.

The knowledge base is small (5 files, ~50 chunks), so it lives in a local
persistent Chroma directory next to the code. It used to support Chroma Cloud,
but Chroma Cloud went read-only on 2026-12-07 and stops serving reads on
2026-12-22, so the Cloud path was removed.

If the collection is empty when the store is first opened (fresh disk, a host
that did not keep build output), it is filled from data/astrology_notes on the
spot, which takes a few seconds.
"""

from __future__ import annotations

import glob
import logging
import os
import threading
from pathlib import Path
from typing import TYPE_CHECKING

# chromadb, langchain_chroma, langchain_huggingface and langchain_text_splitters
# pull in torch/sentence-transformers (~7 s locally, minutes on a small cloud
# CPU). They are imported inside the functions below so the API can import,
# bind its port and pass the host's health check before they load.
if TYPE_CHECKING:
    from langchain_chroma import Chroma

logger = logging.getLogger("astroagent.vectorstore")

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data" / "astrology_notes"
DEFAULT_PERSIST_DIR = BACKEND_DIR / "chroma_db"
COLLECTION_NAME = "astrology_notes"
EMBEDDING_MODEL = "all-MiniLM-L6-v2"
CHUNK_SIZE = 800
CHUNK_OVERLAP = 100


def persist_dir() -> Path:
    """Where the Chroma files live: CHROMA_PERSIST_DIR if writable, else backend/chroma_db."""
    configured = os.getenv("CHROMA_PERSIST_DIR")
    if configured:
        path = Path(configured)
        if not path.is_absolute():
            path = BACKEND_DIR / path
        try:
            path.mkdir(parents=True, exist_ok=True)
            return path
        except OSError as exc:  # e.g. /data with no disk attached
            logger.warning(
                "CHROMA_PERSIST_DIR=%s is not writable (%s); using %s",
                configured, exc, DEFAULT_PERSIST_DIR,
            )
    DEFAULT_PERSIST_DIR.mkdir(parents=True, exist_ok=True)
    return DEFAULT_PERSIST_DIR


def _load_chunks() -> tuple[list[str], list[dict], list[str]]:
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n\n", "\n", ". ", " "],
    )
    texts, metadatas, ids = [], [], []
    for filepath in sorted(glob.glob(str(DATA_DIR / "*.txt"))):
        source = os.path.basename(filepath)
        with open(filepath, "r", encoding="utf-8") as f:
            chunks = splitter.split_text(f.read())
        for i, chunk in enumerate(chunks):
            texts.append(chunk)
            metadatas.append({"source": source, "chunk_index": i})
            ids.append(f"{source}:{i}")
    return texts, metadatas, ids


def ingest_into(store: Chroma) -> int:
    """Upsert every knowledge chunk into the store. Safe to run repeatedly."""
    texts, metadatas, ids = _load_chunks()
    if not texts:
        raise FileNotFoundError(f"No .txt knowledge files found in {DATA_DIR}")
    store.add_texts(texts=texts, metadatas=metadatas, ids=ids)
    # Drop chunks that are no longer produced (old random-id ingests, edited notes).
    stale = set(store._collection.get(include=[])["ids"]) - set(ids)
    if stale:
        store.delete(ids=list(stale))
    return len(texts)


def collection_count(store: Chroma) -> int:
    return store._collection.count()


_store: Chroma | None = None
_store_lock = threading.Lock()


def get_vector_store() -> Chroma:
    """Open the store once per process, filling it first if it is empty.

    Locked so the startup warm-up and an early request don't each load a copy
    of the embedding model (two copies don't fit in a 512 MB instance).
    """
    global _store
    if _store is not None:
        return _store
    with _store_lock:
        if _store is None:
            _store = _open_store()
    return _store


def _open_store() -> Chroma:
    import chromadb
    from langchain_chroma import Chroma
    from langchain_huggingface import HuggingFaceEmbeddings

    path = persist_dir()
    store = Chroma(
        client=chromadb.PersistentClient(path=str(path)),
        collection_name=COLLECTION_NAME,
        embedding_function=HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL),
    )
    if collection_count(store) == 0:
        n = ingest_into(store)
        logger.info("Knowledge base was empty; ingested %d chunks into %s", n, path)
    else:
        logger.info("Knowledge base ready: %d chunks in %s", collection_count(store), path)
    return store

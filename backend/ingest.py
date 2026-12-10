"""Build the local ChromaDB knowledge base.

Runs during the deploy build so the first request doesn't pay for it. It is
idempotent (chunks are upserted by id), and the API also fills an empty store
on first use, so skipping this step is not fatal.

Usage: python ingest.py
"""

from dotenv import load_dotenv

load_dotenv()

from agent.vectorstore import collection_count, get_vector_store, ingest_into, persist_dir  # noqa: E402


def ingest() -> None:
    store = get_vector_store()  # fills the store if it is empty
    n = ingest_into(store)      # refresh in case the notes changed
    print(f"✓ Knowledge base has {collection_count(store)} chunks ({n} upserted) in {persist_dir()}")


if __name__ == "__main__":
    ingest()

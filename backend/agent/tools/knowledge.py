"""Knowledge lookup tool using LangChain and ChromaDB for RAG."""

from langchain_core.tools import tool

from agent.vectorstore import get_vector_store


@tool
def knowledge_lookup(query: str) -> list[str]:
    """Look up astrological concepts, definitions, and interpretation guidelines.

    Use this tool when the user asks general questions about astrology (e.g.
    "what does a retrograde planet mean?", "tell me about the 7th house",
    "what is a grand trine?").

    Args:
        query: The search query string.

    Returns:
        A list of relevant knowledge chunks.
    """
    docs = get_vector_store().similarity_search(query, k=3)
    return [doc.page_content for doc in docs]

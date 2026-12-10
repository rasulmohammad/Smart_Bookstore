"""S5: RAG assistant and inventory administration (owner: Rosina). See docs/design/section1, 1.7."""

from smart_bookstore.rag_inventory.access_policy import AccessPolicy
from smart_bookstore.rag_inventory.inventory_manager import AddBookResult, InventoryManager
from smart_bookstore.rag_inventory.ollama_client import OllamaClient, OllamaUnavailable
from smart_bookstore.rag_inventory.rag_assistant import Answer, RagAssistant
from smart_bookstore.rag_inventory.vector_index import Document, Passage, VectorIndex

__all__ = [
    "AccessPolicy",
    "AddBookResult",
    "Answer",
    "Document",
    "InventoryManager",
    "OllamaClient",
    "OllamaUnavailable",
    "Passage",
    "RagAssistant",
    "VectorIndex",
]

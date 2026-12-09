"""S5: RAG assistant and inventory administration (owner: Rosina). See docs/design/section1, 1.7."""

from smart_bookstore.rag_inventory.access_policy import AccessPolicy
from smart_bookstore.rag_inventory.inventory_manager import AddBookResult, InventoryManager

__all__ = ["AccessPolicy", "AddBookResult", "InventoryManager"]

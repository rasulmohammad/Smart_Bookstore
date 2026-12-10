from . import ORDER_LIST_FILE, json_store


class OrderListPolicy:
    """Keep the to-order and no-order lists from each book's average rating.

    Every call reads the file again, so a long-lived instance never works from stale data.
    """

    @property
    def order_list(self):
        return json_store.read(ORDER_LIST_FILE, [])

    def evaluate_book(self, book_id):
        """Put the book on the to-order list (average above 4) or no-order list (below 2)."""
        books = json_store.read("books", [])
        book = next((b for b in books if b["book_id"] == book_id), None)
        if book is None or book.get("avg_rating") is None:
            return False

        rating = book["avg_rating"]
        to_order = rating > 4
        no_order = rating < 2

        order_list = self.order_list
        item = next((i for i in order_list if i["book_id"] == book_id), None)
        if item is None:
            order_list.append({"book_id": book_id, "to_order": to_order, "no_order": no_order})
        else:
            item["to_order"] = to_order
            item["no_order"] = no_order
        json_store.write(ORDER_LIST_FILE, order_list)
        return True

    def get_to_order(self):
        return [item["book_id"] for item in self.order_list if item["to_order"]]

    def get_no_order(self):
        return [item["book_id"] for item in self.order_list if item["no_order"]]

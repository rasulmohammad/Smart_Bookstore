from . import json_store


class OrderListPolicy:
    def __init__(self):
        self.order_list = json_store.read("order_list", [])

    def evaluate_book(self, book_id):
        books = json_store.read("books", [])

        for book in books:
            if book["book_id"] == book_id:
                res = book["avg_rating"]
                break
        else:
            return False

        to_order = False
        no_order = False

        if res > 4:
            to_order = True
            no_order = False
        elif res < 2:
            to_order = False
            no_order = True

        # check if book already exists in order list
        for item in self.order_list:
            if item["book_id"] == book_id:
                item["to_order"] = to_order
                item["no_order"] = no_order
                break
        else:
            data = {
                "book_id": book_id,
                "to_order": to_order,
                "no_order": no_order
            }
            self.order_list.append(data)

        json_store.write("order_list", self.order_list)

        return True

    def get_to_order(self):
        res = []

        for item in self.order_list:
            if item["to_order"]:
                res.append(item["book_id"])

        return res

    def get_no_order(self):
        res = []

        for item in self.order_list:
            if item["no_order"]:
                res.append(item["book_id"])

        return res
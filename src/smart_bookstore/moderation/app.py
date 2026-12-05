
import webview

from smart_bookstore.moderation import ReviewService


HTML = """
<!doctype html>
<html>
<head>
<meta charset="utf-8">
<style>
    body {
        margin: 0;
        padding: 30px;
        font-family: -apple-system, system-ui, sans-serif;
        background: #f5f5f7;
        color: #222;
    }

    .container {
        max-width: 650px;
        margin: auto;
        background: white;
        padding: 25px;
        border-radius: 12px;
    }

    h1, h2 {
        margin-top: 0;
    }

    label {
        display: block;
        margin-top: 15px;
        margin-bottom: 6px;
        font-weight: 600;
    }

    input, textarea, select {
        width: 100%;
        box-sizing: border-box;
        padding: 10px;
        border: 1px solid #ccc;
        border-radius: 6px;
        font-size: 15px;
    }

    textarea {
        height: 100px;
        resize: vertical;
    }

    button {
        margin-top: 15px;
        padding: 11px 18px;
        border: none;
        border-radius: 6px;
        background: #2563eb;
        color: white;
        font-size: 15px;
        cursor: pointer;
    }

    button:hover {
        background: #1d4ed8;
    }

    .status {
        margin-top: 12px;
        min-height: 20px;
        font-size: 14px;
    }

    .review {
        padding: 15px 0;
        border-bottom: 1px solid #ddd;
    }

    .review p {
        margin-bottom: 0;
        white-space: pre-wrap;
    }

    .empty {
        color: #777;
    }
</style>
</head>

<body>
<div class="container">

    <h1>Book Reviews</h1>

    <h2>Write a Review</h2>

    <label>User ID</label>
    <input id="user" placeholder="Enter your user ID">

    <label>Book ID</label>
    <input id="book" placeholder="Enter book ID">

    <label>Rating</label>
    <select id="rating">
        <option value="5">5 Stars</option>
        <option value="4">4 Stars</option>
        <option value="3">3 Stars</option>
        <option value="2">2 Stars</option>
        <option value="1">1 Star</option>
    </select>

    <label>Comment</label>
    <textarea id="comment" placeholder="Write your review here..."></textarea>

    <button onclick="submitReview()">Submit Review</button>

    <div id="status" class="status"></div>

    <hr style="margin: 25px 0;">

    <h2>Existing Reviews</h2>

    <button onclick="loadReviews()">Refresh Reviews</button>

    <div id="reviews">
        <p class="empty">Enter a Book ID to view reviews.</p>
    </div>

</div>

<script>
    async function submitReview() {
        const user = document.getElementById("user").value.trim();
        const book = document.getElementById("book").value.trim();
        const rating = Number(document.getElementById("rating").value);
        const comment = document.getElementById("comment").value.trim();

        const status = document.getElementById("status");

        if (!user || !book || !comment) {
            status.textContent = "Please complete all fields.";
            return;
        }

        const result = await pywebview.api.submit_review(
            user, book, rating, comment
        );

        if (result.ok) {
            status.textContent = "Review submitted successfully!";
            document.getElementById("comment").value = "";
            await loadReviews();
        } else {
            status.textContent = result.error;
        }
    }

    async function loadReviews() {
        const book = document.getElementById("book").value.trim();
        const container = document.getElementById("reviews");

        if (!book) {
            container.textContent = "Please enter a Book ID first.";
            return;
        }

        const result = await pywebview.api.get_reviews(book);

        container.replaceChildren();

        if (!result.ok) {
            container.textContent = result.error;
            return;
        }

        if (result.reviews.length === 0) {
            container.textContent = "No reviews yet.";
            return;
        }

        for (const review of result.reviews) {
            const item = document.createElement("div");
            item.className = "review";

            const heading = document.createElement("strong");
            heading.textContent =
                "User " + review.user_id + " · " +
                review.rating + "/5 Stars";

            const comment = document.createElement("p");
            comment.textContent = review.comment;

            item.appendChild(heading);
            item.appendChild(comment);

            container.appendChild(item);
        }
    }
</script>

</body>
</html>
"""


class CommentApi:

    def __init__(self):
        self.review_service = ReviewService.ReviewService()

    def submit_review(self, user, book, rating, comment):

        if not 1 <= rating <= 5:
            return {
                "ok": False,
                "error": "Rating must be between 1 and 5."
            }

        try:
            result = self.review_service.submit_review(
                user,
                book,
                rating,
                comment
            )

            if not result:
                return {
                    "ok": False,
                    "error": "Your comment was blocked because it contains more than 3 taboo words."
                }

            return {"ok": True}

        except Exception as err:
            return {
                "ok": False,
                "error": str(err)
            }

    def get_reviews(self, book_id):

        try:
            reviews = self.review_service.get_reviews(book_id)

            return {
                "ok": True,
                "reviews": reviews
            }

        except Exception as err:
            return {
                "ok": False,
                "error": str(err)
            }


def main():
    api = CommentApi()

    webview.create_window(
        "Book Reviews",
        html=HTML,
        js_api=api,
        width=750,
        height=750
    )

    webview.start()


if __name__ == "__main__":
    main()

HTML = """
<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>Taboo Word Manager</title>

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

    input {
        width: 100%;
        box-sizing: border-box;
        padding: 10px;
        border: 1px solid #ccc;
        border-radius: 6px;
        font-size: 15px;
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

    .delete-button {
        margin-top: 0;
        padding: 7px 12px;
        background: #dc2626;
        font-size: 13px;
    }

    .delete-button:hover {
        background: #b91c1c;
    }

    .status {
        margin-top: 12px;
        min-height: 20px;
        font-size: 14px;
    }

    .word {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 12px 0;
        border-bottom: 1px solid #ddd;
    }

    .word strong {
        font-size: 15px;
    }

    .empty {
        color: #777;
    }
</style>
</head>

<body>
<div class="container">

    <h1>Taboo Word Manager</h1>

    <h2>Add Taboo Word</h2>

    <label>Word</label>
    <input id="word" placeholder="Enter a taboo word">

    <button onclick="addWord()">Add Word</button>

    <div id="status" class="status"></div>

    <hr style="margin: 25px 0;">

    <h2>Existing Taboo Words</h2>

    <button onclick="loadWords()">Refresh Words</button>

    <div id="words">
        <p class="empty">Loading taboo words...</p>
    </div>

</div>

<script>
    async function addWord() {
        const wordInput = document.getElementById("word");
        const word = wordInput.value.trim();
        const status = document.getElementById("status");

        if (!word) {
            status.textContent = "Please enter a taboo word.";
            return;
        }

        try {
            const result = await pywebview.api.moderation.add_taboo_word(word);

            if (result.ok) {
                status.textContent = result.message;
                wordInput.value = "";
                await loadWords();
            } else {
                status.textContent = result.error;
            }
        } catch (error) {
            status.textContent = "Unable to add taboo word.";
        }
    }

    async function removeWord(word) {
        const status = document.getElementById("status");

        try {
            const result = await pywebview.api.moderation.remove_taboo_word(word);

            if (result.ok) {
                status.textContent = result.message;
                await loadWords();
            } else {
                status.textContent = result.error;
            }
        } catch (error) {
            status.textContent = "Unable to remove taboo word.";
        }
    }

    async function loadWords() {
        const container = document.getElementById("words");

        try {
            const result = await pywebview.api.moderation.get_taboo_words();

            container.replaceChildren();

            if (!result.ok) {
                container.textContent = result.error;
                return;
            }

            if (result.words.length === 0) {
                const empty = document.createElement("p");
                empty.className = "empty";
                empty.textContent = "No taboo words found.";
                container.appendChild(empty);
                return;
            }

            for (const word of result.words) {
                const item = document.createElement("div");
                item.className = "word";

                const text = document.createElement("strong");
                text.textContent = word;

                const button = document.createElement("button");
                button.className = "delete-button";
                button.textContent = "Remove";
                button.onclick = () => removeWord(word);

                item.appendChild(text);
                item.appendChild(button);

                container.appendChild(item);
            }

        } catch (error) {
            container.textContent = "Unable to load taboo words.";
        }
    }

    window.addEventListener("pywebviewready", loadWords);
</script>

</body>
</html>
"""
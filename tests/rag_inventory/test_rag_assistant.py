import pytest

from smart_bookstore.rag_inventory import AccessPolicy, RagAssistant, VectorIndex
from smart_bookstore.rag_inventory.rag_assistant import (
    ACCESS_DENIED,
    OFFLINE_NO_MATCH,
    SOURCE_LLM,
    SOURCE_OFFLINE,
    SOURCE_RAG,
)
from smart_bookstore.rag_inventory.vector_index import load_documents


@pytest.fixture
def periods():
    return []


@pytest.fixture
def assistant(store, ollama, documents, periods):
    index = VectorIndex(store, ollama)
    index.build_index(load_documents(documents))

    def build_summary(period):
        periods.append(period)
        return {"revenue_cents": 123456, "fines_cents": 300}

    return RagAssistant(AccessPolicy(), index, ollama, build_summary)


def test_store_question_is_answered_from_documents(assistant, ollama):
    ollama.answers = ["You get 10% off."]

    result = assistant.handle_query({"role": "VC"}, "Is there a VIP discount?")

    assert result == {"answer": "You get 10% off.", "source": SOURCE_RAG, "sources": ["VIP perks"]}
    assert "A VIP gets a 10% discount." in ollama.prompts[0]


def test_passages_above_the_role_are_never_sent_to_the_model(assistant, ollama):
    result = assistant.handle_query({"role": "RC"}, "Is there a VIP discount?")

    assert result["source"] == SOURCE_LLM
    assert all("10% discount" not in prompt for prompt in ollama.prompts)


def test_unrelated_question_is_answered_by_the_model_alone(assistant, ollama):
    ollama.answers = ["Mix flour and water."]
    result = assistant.handle_query({"role": "SU"}, "Bread recipe please")

    assert result == {"answer": "Mix flour and water.", "source": SOURCE_LLM, "sources": []}
    assert assistant.label_source(result) == SOURCE_LLM


def test_model_saying_no_answer_falls_back_to_llm(assistant, ollama):
    ollama.answers = ["NO_ANSWER", "General answer."]
    result = assistant.handle_query({"role": "RC"}, "deposit balance")

    assert (result["answer"], result["source"]) == ("General answer.", SOURCE_LLM)
    assert len(ollama.prompts) == 2


@pytest.mark.parametrize("role", ["VS", "RC", "VC", "other"])
def test_financial_question_is_denied_to_everyone_but_su(assistant, periods, role):
    result = assistant.handle_query({"role": role}, "What was the total revenue?")

    assert result == {"answer": ACCESS_DENIED, "source": None, "sources": []}
    assert periods == []


@pytest.mark.parametrize(
    ("question", "period", "label"),
    [
        ("Total fines collected?", None, "all time"),
        (
            "Revenue from 2026-11-30 to 2026-11-01",
            "2026-11-01/2026-11-30",
            "2026-11-01 to 2026-11-30",
        ),
        ("Revenue on 2026-11-05", "2026-11-05/2026-11-05", "2026-11-05"),
    ],
)
def test_su_financial_answer_always_shows_exact_figures(
    assistant, ollama, periods, question, period, label
):
    ollama.answers = ["About $1.2k."]
    result = assistant.handle_query({"role": "SU"}, question)

    assert periods == [period]
    assert result["source"] == SOURCE_RAG
    assert result["answer"] == (
        "About $1.2k.\n\nRevenue from purchases: $1,234.56. Overdraft fines: $3.00. "
        f"Period: {label}."
    )


def test_invalid_date_is_reported(assistant, periods):
    result = assistant.handle_query({"role": "SU"}, "Revenue on 2026-02-30")
    assert "YYYY-MM-DD" in result["answer"]
    assert periods == []


def test_fine_policy_question_is_not_treated_as_financial(assistant, ollama):
    result = assistant.handle_query({"role": "RC"}, "How much is the overdraft fine?")
    assert result["source"] == SOURCE_RAG


def test_offline_answer_uses_the_closest_allowed_section(assistant, ollama):
    ollama.online = False

    result = assistant.handle_query({"role": "RC"}, "What does an overdraft cost?")
    assert result["source"] == SOURCE_OFFLINE
    assert "overdraft costs a fine" in result["answer"]

    result = assistant.handle_query({"role": "VS"}, "What does an overdraft cost?")
    assert result == {"answer": OFFLINE_NO_MATCH, "source": None, "sources": []}


def test_offline_finance_answer_still_gives_the_figures(assistant, ollama):
    ollama.online = False
    result = assistant.handle_query({"role": "SU"}, "total revenue")
    assert result["source"] == SOURCE_OFFLINE
    assert result["answer"].startswith("Revenue from purchases: $1,234.56.")


def test_is_local_question(assistant):
    assert assistant.is_local_question("sign in with face") is True
    assert assistant.is_local_question("vip discount") is False
    assert assistant.is_local_question("vip discount", max_level=3) is True


@pytest.mark.parametrize(
    "question",
    [
        "What's my balance?",
        "what is my current balance",
        "How much is my store balance?",
        "Can you check my balance please",
        "How much money do I have?",
        "balance?",
    ],
)
def test_balance_question_reads_the_users_own_record(assistant, ollama, question):
    result = assistant.handle_query({"user_id": 2, "role": "RC", "balance": 123456}, question)

    assert result == {
        "answer": "Your balance is $1,234.56.",
        "source": SOURCE_RAG,
        "sources": ["Your account"],
    }
    assert ollama.prompts == []


def test_negative_balance_gets_a_hint_and_works_offline(assistant, ollama):
    ollama.online = False
    result = assistant.handle_query({"user_id": 2, "role": "RC", "balance": -100}, "my balance")
    assert result["answer"] == (
        "Your balance is -$1.00. It is below $0.00, so add money from the Balance page."
    )


def test_visitor_is_asked_to_sign_in_for_a_balance(assistant):
    result = assistant.handle_query({"role": "VS"}, "What's my balance?")
    assert result == {"answer": "Sign in to see your balance.", "source": None, "sources": []}


@pytest.mark.parametrize(
    "question",
    ["How do I add money to my balance?", "What happens if my balance goes negative?"],
)
def test_questions_about_how_balances_work_go_to_the_documents(assistant, ollama, question):
    result = assistant.handle_query({"user_id": 2, "role": "RC", "balance": 500}, question)
    assert "Your balance is" not in result["answer"]
    assert ollama.prompts

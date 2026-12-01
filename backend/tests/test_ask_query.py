"""The /ask-query contract, in particular that it refuses rather than guesses."""

import pytest
from fastapi.testclient import TestClient

import main


class Doc:
    def __init__(self, text, **meta):
        self.page_content = text
        self.metadata = meta


@pytest.fixture
def client():
    return TestClient(main.app)


@pytest.fixture
def spy(monkeypatch):
    """Replace the model call so no Ollama server is needed, and record its use."""
    calls = []

    def fake_model(context, question, user_sentiment):
        calls.append({"context": context, "question": question,
                      "user_sentiment": user_sentiment})
        return "stub answer"

    monkeypatch.setattr(main, "query_hr_agent", fake_model)
    monkeypatch.setattr(main.sentiment, "classify", lambda text: "neutral")
    return calls


def test_blank_question_is_rejected(client, spy):
    assert client.post("/ask-query", json={"question": "   "}).status_code == 400
    assert not spy


def test_missing_question_field_is_rejected(client):
    assert client.post("/ask-query", json={}).status_code == 422


def test_it_refuses_when_nothing_clears_the_threshold(client, spy, monkeypatch):
    monkeypatch.setattr(main, "search", lambda q: [])
    body = client.post("/ask-query", json={"question": "what is the pet policy"}).json()

    assert body["grounded"] is False
    assert body["sources"] == []
    assert "could not find" in body["answer"].lower()
    # The point of the gate: the model is never asked to fill the gap.
    assert not spy, "the model was called despite no relevant policy text"


def test_it_answers_and_cites_when_retrieval_succeeds(client, spy, monkeypatch):
    hits = [(Doc("Carry forward is capped at 15 days.",
                 source="Sample-HR-Policy.pdf", page=4), 0.82)]
    monkeypatch.setattr(main, "search", lambda q: hits)

    body = client.post("/ask-query", json={"question": "how much leave carries over"}).json()

    assert body["grounded"] is True
    assert body["answer"] == "stub answer"
    assert body["sources"] == [{"source": "Sample-HR-Policy.pdf", "page": 4, "score": 0.82}]

    assert len(spy) == 1
    # The retrieved text reaches the prompt, labelled with where it came from.
    assert "Carry forward is capped at 15 days." in spy[0]["context"]
    assert "[Sample-HR-Policy.pdf, page 4]" in spy[0]["context"]
    assert spy[0]["user_sentiment"] == "neutral"


def test_retrieval_failure_is_a_502_not_a_wrong_answer(client, spy, monkeypatch):
    def boom(q):
        raise RuntimeError("chroma is down")

    monkeypatch.setattr(main, "search", boom)
    assert client.post("/ask-query", json={"question": "x"}).status_code == 502
    assert not spy


def test_model_failure_is_a_502(client, monkeypatch):
    monkeypatch.setattr(main, "search",
                        lambda q: [(Doc("t", source="p.pdf", page=1), 0.9)])
    monkeypatch.setattr(main.sentiment, "classify", lambda t: "neutral")

    def boom(**kwargs):
        raise RuntimeError("ollama is down")

    monkeypatch.setattr(main, "query_hr_agent", boom)
    assert client.post("/ask-query", json={"question": "x"}).status_code == 502


# ---- upload ----

def test_non_pdf_upload_is_rejected(client):
    r = client.post("/upload-policy", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert r.status_code == 400


def test_sentiment_falls_back_to_neutral_when_unavailable(monkeypatch):
    import sentiment
    monkeypatch.setattr(sentiment, "get_pipeline", lambda: None)
    assert sentiment.classify("I am furious about this") == "neutral"
    assert sentiment.classify("") == "neutral"

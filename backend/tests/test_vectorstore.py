"""Chunking, source metadata and the relevance gate.

None of this needs Ollama or chromadb: the store is stubbed, so what is under
test is the logic this project actually added rather than LangChain itself.
"""

import os

import pytest

import vectorstore

PDF = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "policy_uploads", "Sample-HR-Policy.pdf")


class StubStore:
    """Records what would have been embedded, and returns canned hits."""

    def __init__(self, hits=None):
        self.added = []
        self._hits = hits or []

    def add_documents(self, docs):
        self.added.extend(docs)

    def similarity_search_with_relevance_scores(self, query, k=5):
        return self._hits[:k]


@pytest.fixture
def stub(monkeypatch):
    s = StubStore()
    monkeypatch.setattr(vectorstore, "get_vector_store", lambda: s)
    return s


def test_ingest_splits_the_pdf_into_several_chunks(stub):
    count = vectorstore.ingest_pdf(PDF)
    assert count > 1, "a multi-page policy should produce more than one chunk"
    assert count == len(stub.added)


def test_every_chunk_carries_its_source_and_page(stub):
    vectorstore.ingest_pdf(PDF)
    assert stub.added, "nothing was indexed"
    for doc in stub.added:
        assert doc.metadata["source"] == "Sample-HR-Policy.pdf"
        assert isinstance(doc.metadata["chunk"], int)
        # Pages are reported 1-indexed, the way a reader counts them.
        assert doc.metadata["page"] is None or doc.metadata["page"] >= 1


def test_source_name_can_be_overridden(stub):
    vectorstore.ingest_pdf(PDF, source_name="Leave-Policy-2026.pdf")
    assert {d.metadata["source"] for d in stub.added} == {"Leave-Policy-2026.pdf"}


def test_chunks_respect_the_configured_size(stub):
    vectorstore.ingest_pdf(PDF)
    oversized = [d for d in stub.added if len(d.page_content) > vectorstore.CHUNK_SIZE + 50]
    assert not oversized, "splitter produced chunks well over the configured size"


# ---- the gate ----

class Doc:
    def __init__(self, text="x", **meta):
        self.page_content = text
        self.metadata = meta


def test_search_drops_hits_below_the_threshold(monkeypatch):
    weak = [(Doc("irrelevant"), 0.10), (Doc("also irrelevant"), 0.05)]
    monkeypatch.setattr(vectorstore, "get_vector_store", lambda: StubStore(weak))
    assert vectorstore.search("anything", threshold=0.35) == []


def test_search_keeps_hits_at_or_above_the_threshold(monkeypatch):
    mixed = [(Doc("good"), 0.80), (Doc("borderline"), 0.35), (Doc("weak"), 0.20)]
    monkeypatch.setattr(vectorstore, "get_vector_store", lambda: StubStore(mixed))
    kept = vectorstore.search("anything", threshold=0.35)
    assert [round(s, 2) for _, s in kept] == [0.80, 0.35]


def test_format_context_labels_each_chunk_with_source_and_page():
    hits = [(Doc("Carry forward is capped at 15 days.", source="Sample-HR-Policy.pdf", page=4), 0.9)]
    out = vectorstore.format_context(hits)
    assert "[Sample-HR-Policy.pdf, page 4]" in out
    assert "Carry forward is capped at 15 days." in out


def test_format_context_omits_the_page_when_unknown():
    hits = [(Doc("text", source="Sample-HR-Policy.pdf", page=None), 0.9)]
    assert "[Sample-HR-Policy.pdf]" in vectorstore.format_context(hits)


def test_citations_report_source_page_and_score():
    hits = [(Doc("t", source="Sample-HR-Policy.pdf", page=2), 0.8123)]
    assert vectorstore.citations(hits) == [
        {"source": "Sample-HR-Policy.pdf", "page": 2, "score": 0.812}
    ]

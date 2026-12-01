"""Policy PDFs in, retrieved chunks out.

Ingestion and retrieval both live here so there is one definition of the
collection, the embedding model and the relevance gate. `main.py` calls
`ingest_pdf` when a policy is uploaded and `search` when a question arrives.
"""

import os


try:
    from langchain_text_splitters import RecursiveCharacterTextSplitter
except ImportError:  # older langchain layouts
    from langchain.text_splitter import RecursiveCharacterTextSplitter

DB_LOCATION = os.getenv("CHROMA_DIR", "./chrome_langchain_db")
COLLECTION = "policy_uploads"
EMBED_MODEL = os.getenv("EMBED_MODEL", "mxbai-embed-large")

# How many chunks to consider, and how relevant the best one must be before we
# answer at all. Scores from Chroma are normalised to 0..1, higher is better.
# The gate is the whole point: an HR policy answer invented from nothing is
# worse than no answer, so below the threshold the caller refuses instead.
TOP_K = int(os.getenv("RETRIEVAL_TOP_K", "5"))
SCORE_THRESHOLD = float(os.getenv("RETRIEVAL_SCORE_THRESHOLD", "0.35"))

# Chunks small enough that a retrieved hit is one rule rather than one page,
# with an overlap so a rule split across a boundary is still whole somewhere.
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "1000"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "150"))

_store = None


def get_vector_store():
    """One Chroma handle per process. Building it re-opens the DB, so cache it."""
    global _store
    if _store is None:
        # Imported here, not at module scope: chromadb and the Ollama client
        # are only needed once something actually touches the database, and
        # keeping them out of import makes the chunking and gating testable
        # without either installed.
        from langchain_chroma import Chroma
        from langchain_ollama import OllamaEmbeddings

        _store = Chroma(
            collection_name=COLLECTION,
            persist_directory=DB_LOCATION,
            embedding_function=OllamaEmbeddings(model=EMBED_MODEL),
        )
    return _store


def get_retriever():
    """Kept for callers that want a plain LangChain retriever."""
    return get_vector_store().as_retriever(search_kwargs={"k": TOP_K})


def ingest_pdf(path, source_name=None):
    """Split a policy PDF into chunks and add them to the collection.

    Every chunk carries the file it came from and its page, so an answer can
    cite "Sample-HR-Policy.pdf, page 4" rather than asserting something unattributable.
    Returns the number of chunks added.
    """
    # pypdf directly rather than langchain_community's PyPDFLoader: that
    # package is being sunset, pypdf is already a dependency, and the page
    # metadata is rewritten below regardless of who produced it.
    from langchain_core.documents import Document
    from pypdf import PdfReader

    reader = PdfReader(path)
    pages = [
        Document(page_content=page.extract_text() or "", metadata={"page": i})
        for i, page in enumerate(reader.pages)
    ]
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP
    )
    chunks = [c for c in splitter.split_documents(pages) if c.page_content.strip()]

    name = source_name or os.path.basename(path)
    for i, chunk in enumerate(chunks):
        # PyPDFLoader pages are 0-indexed; humans count from 1.
        page = chunk.metadata.get("page")
        chunk.metadata = {
            "source": name,
            "page": (page + 1) if isinstance(page, int) else None,
            "chunk": i,
        }

    if chunks:
        get_vector_store().add_documents(chunks)
    return len(chunks)


def search(question, k=None, threshold=None):
    """Return [(Document, score)] above the relevance gate, best first.

    An empty list means nothing in the indexed policies was close enough, and
    the caller must refuse rather than ask the model to improvise.
    """
    k = TOP_K if k is None else k
    threshold = SCORE_THRESHOLD if threshold is None else threshold
    hits = get_vector_store().similarity_search_with_relevance_scores(question, k=k)
    return [(doc, score) for doc, score in hits if score >= threshold]


def format_context(hits):
    """Lay out retrieved chunks for the prompt, each labelled with its source."""
    blocks = []
    for doc, score in hits:
        page = doc.metadata.get("page")
        where = doc.metadata.get("source", "unknown")
        if page:
            where += f", page {page}"
        blocks.append(f"[{where}]\n{doc.page_content}")
    return "\n\n".join(blocks)


def citations(hits):
    """The source list returned alongside an answer."""
    return [
        {
            "source": doc.metadata.get("source"),
            "page": doc.metadata.get("page"),
            "score": round(float(score), 3),
        }
        for doc, score in hits
    ]

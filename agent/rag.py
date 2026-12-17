"""PDF ingestion and conditional dense/sparse/hybrid service-manual retrieval."""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path
import re
from typing import Sequence
from functools import lru_cache
import math

import pdfplumber
from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from rank_bm25 import BM25Okapi

from config import settings

_MANUAL_TYPES = {
    "air_conditioner": ("air conditioner", "air conditioning", " hvac ", " ac "),
    "distribution_transformer": ("transformer", "electrical distribution"),
    "consumer_services": ("consumer service",),
    "oven": ("oven", "stove", "cooker"),
    "plumbing": ("plumber", "plumbing", "tap", "faucet", "sink"),
    "refrigerator": ("refrigerator", "fridge", "freezer"),
    "washing_machine": ("washing machine", "washer", "laundry"),
    "water_pump": ("water pump", "pump"),
}

_GREETING_TERMS = {
    "hello", "hi", "hey", "good morning", "good evening", "thanks", "thank you",
}
_WORKER_TERMS = {
    "book", "booking", "worker", "technician", "professional", "plumber",
    "electrician", "someone", "repair service",
}


@lru_cache(maxsize=1)
def _embeddings() -> HuggingFaceEmbeddings:
    """Load and reuse the configured sentence embedding model."""
    return HuggingFaceEmbeddings(
        model_name=settings.embedding_model,
        model_kwargs={"device": "cpu"},
        encode_kwargs={"normalize_embeddings": True},
    )


def _normalized(value: str) -> str:
    """Normalize text so manual names and query terms can be compared."""
    return f" {re.sub(r'[^a-z0-9]+', ' ', value.casefold()).strip()} "


def _manual_type(filename: str) -> str:
    """Guess the appliance category from a manual filename."""
    normalized_name = _normalized(filename)
    for manual_type, terms in _MANUAL_TYPES.items():
        if any(_normalized(term) in normalized_name for term in terms):
            return manual_type
    return "general"


def _query_manual_type(query: str) -> str | None:
    """Return a category only when the query matches one manual type."""
    normalized_query = _normalized(query)
    matched_types = [
        manual_type
        for manual_type, terms in _MANUAL_TYPES.items()
        if any(_normalized(term) in normalized_query for term in terms)
    ]
    return matched_types[0] if len(matched_types) == 1 else None


def _format_table(table: list[list[str | None]], table_number: int) -> str:
    """Turn extracted PDF table cells into searchable plain text."""
    rows = [
        [re.sub(r"\s+", " ", cell).strip() if cell else "" for cell in row]
        for row in table
    ]
    rows = [row for row in rows if any(row)]
    if not rows:
        return ""

    formatted_rows = [
        f"Row {row_number}: " + " | ".join(value or "(blank)" for value in row)
        for row_number, row in enumerate(rows, start=1)
    ]
    return f"Table {table_number}:\n" + "\n".join(formatted_rows)


@lru_cache(maxsize=1)
def _vector_store():
    """Open and reuse the configured PostgreSQL vector collection."""
    try:
        from langchain_postgres import PGVector
    except (ImportError, Exception) as exc:
        raise RuntimeError(
            "PostgreSQL PGVector is unavailable in this environment "
            "because the database driver could not be loaded."
        ) from exc
    return PGVector(
            embeddings=_embeddings(),
            collection_name=settings.vector_collection,
            connection=settings.database_url,
            use_jsonb=True,
        )


def ingest_pdfs(paths: Sequence[str | Path]) -> int:
    """Extract, chunk, embed, and store the provided PDFs; return chunk count."""
    if not paths:
        raise ValueError("No PDF service manuals were provided.")

    documents: list[Document] = []
    for path_value in paths:
        path = Path(path_value)
        if path.suffix.lower() != ".pdf":
            raise ValueError(f"Only PDF manuals are supported: {path.name}")
        if not path.is_file():
            raise FileNotFoundError(f"Manual not found: {path}")

        manual_id = hashlib.sha256(path.name.casefold().encode("utf-8")).hexdigest()[:16]
        manual_title = path.stem.replace("_", " ").replace("-", " ").strip()
        appliance_type = _manual_type(path.stem)
        extracted_text = False
        with pdfplumber.open(path) as pdf:
            pages = pdf.pages
            for page_number, page in enumerate(pages):
                page_content = page.extract_text() or ""
                tables = page.extract_tables()
                table_text = [
                    _format_table(table, table_number)
                    for table_number, table in enumerate(tables, start=1)
                ]
                table_text = [text for text in table_text if text]
                if table_text:
                    page_content = "\n\n".join([page_content, *table_text]).strip()
                if page_content.strip():
                    extracted_text = True
                    documents.append(
                        Document(
                            page_content=page_content,
                            metadata={
                                "source": path.name,
                                "page": page_number,
                                "manual_id": manual_id,
                                "manual_title": manual_title,
                                "appliance_type": appliance_type,
                                "has_tables": bool(table_text),
                                "table_count": len(table_text),
                                "page_count": len(pages),
                                "document_type": "service_manual",
                            },
                        )
                    )
        if not extracted_text:
            raise ValueError(
                f"No text could be extracted from {path.name}; "
                "the PDF may require OCR before indexing."
            )

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        add_start_index=True,
    )
    chunks = splitter.split_documents(documents)
    if not chunks:
        raise ValueError("The selected PDFs did not produce any searchable text.")

    ids = []
    for chunk in chunks:
        identity = (
            f"{chunk.metadata.get('source', '')}\0"
            f"{chunk.metadata.get('page', '')}\0"
            f"{chunk.metadata.get('start_index', '')}\0{chunk.page_content}"
        )
        ids.append(hashlib.sha256(identity.encode("utf-8")).hexdigest())

    _vector_store().add_documents(chunks, ids=ids)
    return len(chunks)


def is_manual_retrieval_needed(query: str) -> bool:
    """Suppress retrieval for greetings, worker requests, and general chat."""
    normalized = _normalized(query)
    if any(term in normalized for term in _GREETING_TERMS):
        if not _query_manual_type(query):
            return False
    if any(term in normalized for term in _WORKER_TERMS):
        if not _query_manual_type(query):
            return False
    if len(query.strip().split()) < 2:
        return False
    return _query_manual_type(query) is not None


def _bm25_corpus() -> list[Document]:
    """Build a local sparse corpus from the existing PDFs as a robust fallback."""
    manuals_dir = Path(__file__).resolve().parent / "service manuals"
    documents: list[Document] = []
    if not manuals_dir.is_dir():
        return documents
    for path in sorted(manuals_dir.glob("*.pdf")):
        try:
            with pdfplumber.open(path) as pdf:
                appliance_type = _manual_type(path.stem)
                for page_number, page in enumerate(pdf.pages):
                    text = (page.extract_text() or "").strip()
                    if not text:
                        continue
                    for chunk in RecursiveCharacterTextSplitter(
                        chunk_size=settings.chunk_size,
                        chunk_overlap=settings.chunk_overlap,
                        add_start_index=True,
                    ).split_text(text):
                        documents.append(
                            Document(
                                page_content=chunk,
                                metadata={
                                    "source": path.name,
                                    "manual_title": path.stem.replace("-", " ").strip(),
                                    "page": page_number,
                                    "appliance_type": appliance_type,
                                    "document_type": "service_manual",
                                },
                            )
                        )
        except Exception:
            continue
    return documents


@lru_cache(maxsize=1)
def _sparse_index() -> tuple[list[Document], BM25Okapi | None]:
    documents = _bm25_corpus()
    if not documents:
        return documents, None
    tokenized = [_normalized(doc.page_content).split() for doc in documents]
    return documents, BM25Okapi(tokenized)


def _compatible_documents(
    documents: Sequence[Document],
    manual_type: str | None,
) -> list[Document]:
    if not manual_type:
        return list(documents)
    compatible = [
        doc
        for doc in documents
        if doc.metadata.get("appliance_type") in {manual_type, "general"}
    ]
    return compatible or list(documents)


def _rank_fusion(
    ranked_lists: Sequence[Sequence[Document]],
    rrf_k: int = 60,
) -> list[tuple[Document, float]]:
    scores: dict[str, float] = {}
    documents: dict[str, Document] = {}
    for ranked in ranked_lists:
        for rank, document in enumerate(ranked, start=1):
            key = (
                f"{document.metadata.get('source', '')}|"
                f"{document.metadata.get('page', '')}|"
                f"{document.page_content[:160]}"
            )
            documents[key] = document
            scores[key] = scores.get(key, 0.0) + 1.0 / (rrf_k + rank)
    return [(documents[key], scores[key]) for key in sorted(
        scores, key=lambda item: scores[item], reverse=True
    )]


def _mmr_select(
    candidates: Sequence[tuple[Document, float]],
    k: int,
) -> list[Document]:
    """Select diverse chunks while preserving rank-fusion relevance."""
    if not candidates:
        return []
    selected: list[Document] = []
    remaining = list(candidates)
    for _ in range(min(k, len(remaining))):
        if not selected:
            chosen_index = 0
        else:
            selected_tokens = {
                token
                for doc in selected
                for token in _normalized(doc.page_content).split()
            }
            chosen_index = max(
                range(len(remaining)),
                key=lambda index: remaining[index][1]
                - 0.35
                * len(
                    selected_tokens.intersection(
                        set(_normalized(remaining[index][0].page_content).split())
                    )
                )
                / max(
                    1,
                    len(set(_normalized(remaining[index][0].page_content).split())),
                ),
            )
        selected.append(remaining.pop(chosen_index)[0])
    return selected


def _relevance_score(query: str, documents: Sequence[Document]) -> float:
    query_terms = set(_normalized(query).split())
    if not query_terms or not documents:
        return 0.0
    document_terms = set(
        term
        for document in documents
        for term in _normalized(document.page_content).split()
    )
    overlap = query_terms.intersection(document_terms)
    return len(overlap) / max(1, len(query_terms))


def retrieve_manuals(query: str) -> list[Document]:
    """Hybrid retrieval with dense/sparse ranking, MMR, relevance, and bounded retry."""
    if not is_manual_retrieval_needed(query):
        return []

    manual_type = _query_manual_type(query)
    search_query = query
    ranked_lists: list[list[Document]] = []

    try:
        vector_store = _vector_store()
        dense_kwargs = {"k": settings.rag_k, "fetch_k": settings.rag_fetch_k}
        if manual_type:
            dense = vector_store.max_marginal_relevance_search(
                search_query,
                filter={
                    "$or": [
                        {"appliance_type": manual_type},
                        {"appliance_type": "general"},
                    ]
                },
                **dense_kwargs,
            )
        else:
            dense = vector_store.max_marginal_relevance_search(
                search_query, **dense_kwargs
            )
        ranked_lists.append(_compatible_documents(dense, manual_type))
    except Exception:
        pass

    corpus, bm25 = _sparse_index()
    if bm25 is not None:
        scores = bm25.get_scores(_normalized(search_query).split())
        candidates = sorted(
            zip(corpus, scores),
            key=lambda item: item[1],
            reverse=True,
        )
        sparse = [document for document, _ in candidates[: settings.rag_fetch_k]]
        ranked_lists.append(_compatible_documents(sparse, manual_type))

    for retry_number in range(settings.rag_max_retries + 1):
        fused = _rank_fusion(ranked_lists)
        selected = _mmr_select(fused, settings.rag_k)
        if _relevance_score(search_query, selected) >= settings.rag_relevance_threshold:
            return selected
        if retry_number >= settings.rag_max_retries:
            break
        appliance_label = manual_type.replace("_", " ") if manual_type else ""
        retry_terms = " ".join(
            term for term in (appliance_label, "troubleshooting", "manual", "symptom")
            if term
        )
        search_query = f"{query} {retry_terms}".strip()
        ranked_lists = []
        try:
            vector_store = _vector_store()
            retry_dense = vector_store.similarity_search(
                search_query,
                k=settings.rag_fetch_k,
            )
            ranked_lists.append(_compatible_documents(retry_dense, manual_type))
        except Exception:
            pass
        if bm25 is not None:
            retry_scores = bm25.get_scores(_normalized(search_query).split())
            candidates = sorted(
                zip(corpus, retry_scores),
                key=lambda item: item[1],
                reverse=True,
            )
            ranked_lists.append(
                _compatible_documents(
                    [document for document, _ in candidates[: settings.rag_fetch_k]],
                    manual_type,
                )
            )

    return []

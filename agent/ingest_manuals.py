"""Index the project's existing PDFs from the service manuals folder."""

from __future__ import annotations

from pathlib import Path

from rag import ingest_pdfs


def main() -> None:
    """Find local service manuals, index them, and report the chunk count."""
    manuals_dir = Path(__file__).resolve().parent / "service manuals"
    pdfs = sorted(manuals_dir.glob("*.pdf"))
    if not pdfs:
        raise FileNotFoundError(f"No PDF manuals found in {manuals_dir}")

    chunk_count = ingest_pdfs(pdfs)
    print(f"Indexed {len(pdfs)} PDF(s) into {chunk_count} searchable chunks.")


if __name__ == "__main__":
    main()

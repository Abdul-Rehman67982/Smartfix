# SmartFix AI

## Service manual RAG setup

The PDFs already in `service manuals/` are indexed into PostgreSQL with
pgvector. Users do not upload manuals through the app.

From the project directory, create and activate the virtual environment and
install dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Start PostgreSQL with pgvector, then index the local manuals. Run indexing once
initially and again when the PDFs in `service manuals/` change:

```powershell
docker compose up -d db
python ingest_manuals.py
```

The script extracts PDF text and tables (as readable row text), splits the
content into overlapping chunks, embeds each chunk with the configured Hugging
Face model, and stores vectors plus source, page, manual ID/title, appliance
type, and table-presence metadata in the `service_manuals` pgvector collection.
The embedding model is downloaded on first use.

Start the app after indexing:

```powershell
python app.py
```

For each problem description, SmartFix uses appliance-type metadata to narrow
MMR retrieval when the query names a known appliance. Otherwise, it searches
the whole collection. Retrieved chunks are evidence for the troubleshooting
response, which includes manual filenames and page numbers. Scanned PDFs that
contain no extractable text need OCR before indexing. Diagram processing is
not included yet.

## Voice input

Set `GROQ_API_KEY` and any model overrides in the project root `.env`. The
agent and API share this single environment file.

Record a problem description with the microphone or upload an audio recording,
then select **Transcribe Voice**. SmartFix uses Groq Whisper
(`GROQ_STT_MODEL`, default `whisper-large-v3-turbo`) to put the transcript into
the problem description box. Review or edit the transcript, then select
**Analyze Problem**. The transcription request lets Whisper detect the spoken
language automatically. Audio files must be under 25 MB and use a supported
format (WAV, MP3, M4A, OGG, WebM, MP4, MPEG, MPGA, or FLAC).

## Agentic workflow

The agent uses LangGraph when available and a deterministic graph fallback if
the installed LangGraph runtime cannot load in the local Python environment.
Conversation state is isolated by thread and is reset through the Gradio
"Reset conversation" action.

The central workflow performs deterministic intent, appliance, safety, and
customer-choice routing before optional retrieval or worker handling. Dense
PGVector retrieval is combined with local BM25 sparse retrieval and rank
fusion. MMR-style diversity selection, appliance compatibility filtering,
relevance grading, and two bounded query retries are used for DIY guidance.

The worker workflow is an integration boundary only. It does not call the
FastAPI backend and never fabricates workers or successful bookings.

Install and test:

```powershell
python -m pip install -r requirements.txt
python -m pytest -q test_agentic.py
python app.py
```

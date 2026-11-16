# Debate RAG Engine

A zero-VRAM, multimodal, multi-document claim verification and debate synthesis engine powered by **FastAPI**, **LangGraph**, **Qdrant**, **ONNX Runtime (CPU)**, and **Google Gemini**.

Designed to run completely on CPU (**0 MiB GPU VRAM**), the engine cross-references multiple uploaded PDFs, indexes both prose and embedded raster/vector figures, fuses semantic and lexical retrieval via Reciprocal Rank Fusion (RRF), and streams verifiable verdicts backed by highlighted PDF page artifacts.

---

## Core Capabilities

- **Zero-VRAM ONNX CPU Inference:** Both CLIP text (`clip_text_optimized.onnx`) and CLIP vision (`clip_vision_optimized.onnx`) encoders, alongside the `ms-marco-MiniLM-L-6-v2` Cross-Encoder reranker, run strictly on `CPUExecutionProvider` with **0 MiB GPU memory overhead**.
- **Three-Stage Multimodal Hybrid Retrieval:**
  1. **Dense + Lexical Search:** Combines 512-dim ONNX CLIP cosine similarity with a zero-dependency full-chunk **BM25Okapi** scorer (bypassing CLIP's 77-token truncation cutoff for exact metrics, hyperparameters, and acronyms).
  2. **Reciprocal Rank Fusion (RRF):** Merges semantic and lexical rankings per document before reranking.
  3. **Cross-Encoder Reranking & Balancing:** Scores full passages with `ms-marco-MiniLM-L-6-v2` and enforces balanced representation across all active PDFs.
- **Raster & Vector PDF Figure Indexing:** Extracts embedded XObject bitmaps as well as vector-drawn LaTeX/Matplotlib figures via PyMuPDF, embeds them into the shared 512-dim CLIP space, and passes matched PNGs to Gemini via multimodal `inlineData`.
- **Gated Hybrid Web Fallback:** Uses a LangGraph conditional router (`grade_evidence` $\rightarrow$ `web_search`) to query DuckDuckGo (`ddgs`) **only** when explicitly toggled on in the UI and local PDF evidence is insufficient—preventing web leaks during strict document verification.
- **Interactive Visual Citation UI:**
  - Real-time Server-Sent Events (SSE) streaming at `temperature=0.0`.
  - Layout-aware PyMuPDF yellow highlight rendering of cited PDF pages with automatic 20-file disk pruning.
  - Clickable inline `[filename.pdf, p.X]` badges linked to a fullscreen multi-page artifact carousel (`ArrowLeft` / `ArrowRight` / `Esc`).
  - One-click **Export .MD** audit report download.

---

## Architecture

```text
                        ┌─────────────────────────────────────────┐
                        │           PDF Ingestion (CPU)           │
                        │  PyMuPDF Text + Raster/Vector Figures   │
                        │    └─► ONNX CLIP Text & Vision (512d)   │
                        │         └─► Local Qdrant (Cosine)       │
                        └────────────────────┬────────────────────┘
                                             │
┌────────────────────┐  ┌────────────────────▼────────────────────┐
│  index.html (UI)   │  │     Three-Stage Hybrid Retrieval        │
│  • Claim Input     ├─►│  1. ONNX CLIP Dense + Full-Chunk BM25   │
│  • Web Toggle      │  │  2. Reciprocal Rank Fusion (RRF)        │
│  • SSE Stream      │  │  3. Cross-Encoder Reranker + Doc Cap    │
│  • Citation Badges │  └────────────────────┬────────────────────┘
│  • Carousel Modal  │                       │
│  • Export .MD      │  ┌────────────────────▼────────────────────┐
└─────────▲──────────┘  │         LangGraph State Machine         │
          │             │  retrieve ─► grade_evidence             │
          │             │               ├─(if needed & allowed)─► web_search (DDGS)
          │             │               └─► generate_verdict      │
          │             └────────────────────┬────────────────────┘
          │                                  │
          │             ┌────────────────────▼────────────────────┐
          └─────────────┤     FastAPI + Gemini REST Streaming     │
                        │  • Multimodal parts (Text + Figure PNG) │
                        │  • PyMuPDF Highlighted Page Artifacts   │
                        └─────────────────────────────────────────┘
```

---

## Project Structure

```text
debate_rag/
├── main.py                    # FastAPI app, SSE streaming, artifact pruning, PDF CRUD
├── agent.py                   # LangGraph workflow & PyMuPDF highlight citation renderer
├── retrieve.py                # ONNX CPU encoders, BM25 + RRF fusion, Cross-Encoder reranker
├── ingest.py                  # Semantic chunking & raster/vector figure extraction
├── export_onnx.py             # Exports CLIP text encoder to ONNX (CPU)
├── export_vision_onnx.py      # Exports CLIP vision encoder to ONNX (CPU)
├── index.html                 # Dark-mode frontend UI with carousel & Markdown export
├── verify_all.py              # End-to-end 6-test full-stack verification suite
├── requirements.txt           # Python dependencies
├── data/
│   ├── pdfs/                  # Active uploaded PDFs
│   ├── figures/               # Extracted raster & vector PDF figures
│   └── images/                # Rendered highlighted citation pages (auto-pruned to 20)
└── qdrant_data/               # Embedded local Qdrant vector storage
```

---

## Quickstart

### 1. Environment Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file in the project root with your Gemini API key:

```env
GOOGLE_API_KEY=your_gemini_api_key_here
```

### 2. Export ONNX CPU Models (One-Time Setup)

Generate both optimized ONNX encoders so runtime execution requires **0 MiB GPU VRAM**:

```bash
python export_onnx.py
python export_vision_onnx.py
```

### 3. Start the Server

```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Open `http://127.0.0.1:8000` in your browser, upload two or more PDFs via the sidebar, and submit a claim for cross-document evaluation.

---

## End-to-End Verification

With the FastAPI server running and at least two PDFs ingested (`test1.pdf`, `test2.pdf`), run the full-stack verification suite:

```bash
python verify_all.py
```

The suite validates:
- **Test 0:** Server health, ONNX model artifacts, and frontend UI bindings.
- **Test 1:** Hybrid Dense + BM25 cross-document retrieval and citation badge mapping.
- **Test 2:** Multimodal figure retrieval (`ONNX Vision` + `Gemini inlineData`).
- **Test 3:** Strict out-of-domain isolation (`INCONCLUSIVE` with zero web leaks or false highlights).
- **Test 4:** Gated DuckDuckGo web fallback routing when enabled.
- **Test 5:** Multi-page artifact deduplication and 20-file disk pruning enforcement.

---

## API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Serves the single-page web interface (`index.html`). |
| `POST` | `/evaluate_claim` | Runs LangGraph retrieval + grading and streams Gemini's verdict via SSE. |
| `POST` | `/generate_artifact` | Renders highlighted PDF page PNGs for cited `[doc.pdf, Page X]` quotes. |
| `GET` | `/documents` | Lists all active PDFs currently indexed in Qdrant. |
| `POST` | `/upload_pdf` | Ingests a PDF into Qdrant (semantic text chunks + extracted figures). |
| `DELETE` | `/documents/{filename}` | Deletes a PDF from disk and purges its vectors and extracted figures. |
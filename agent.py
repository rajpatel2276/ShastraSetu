import os
import time
import base64
import mimetypes
import pymupdf
import requests
from typing import TypedDict, List
from langgraph.graph import StateGraph, END
from ddgs import DDGS
from retrieve import search_evidence
from dotenv import load_dotenv

load_dotenv()


# 1. Multimodal REST API Execution (Used only when optional web-search grading is enabled)
def call_gemini(prompt: str, image_paths: List[str] = None) -> str:
    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise ValueError("Critical Error: GOOGLE_API_KEY is missing. Ensure it is in your .env file or exported.")

    parts = [{"text": prompt}]

    if image_paths:
        for img_path in image_paths:
            if os.path.exists(img_path):
                mime_type, _ = mimetypes.guess_type(img_path)
                with open(img_path, "rb") as f:
                    b64_data = base64.b64encode(f.read()).decode("utf-8")
                parts.append({
                    "inlineData": {
                        "mimeType": mime_type or "image/png",
                        "data": b64_data
                    }
                })

    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "temperature": 0.0,
            "maxOutputTokens": 50
        }
    }
    headers = {"Content-Type": "application/json"}

    models_to_try = [
        "gemini-3.5-flash-lite",
        "gemini-3.8-flash",
        "gemini-4-argon"
    ]

    for model in models_to_try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        for _ in range(2):
            try:
                response = requests.post(url, headers=headers, json=payload, timeout=15)
            except requests.exceptions.Timeout:
                print(f"    [Timeout] {model} network request hung for >15s. Cascading...")
                break

            if response.status_code == 200:
                return response.json()["candidates"][0]["content"]["parts"][0]["text"]
            elif response.status_code == 503:
                time.sleep(2)
                continue
            elif response.status_code in [429, 404]:
                break

        if 'response' in locals() and response.status_code not in [429, 503, 404]:
            raise Exception(f"API Error ({response.status_code}): {response.text}")

    raise Exception("Critical: All Google model fallbacks and daily quotas have been exhausted.")


# 2. Define Complete Agent State Schema
class AgentState(TypedDict):
    claim: str
    allow_web_search: bool
    text_context: List[str]
    web_context: List[str]
    retrieved_metadata: List[dict]
    image_context: List[str]
    needs_web_search: bool
    final_prompt: str
    final_response: str


def generate_highlighted_citation(text_chunk, page_num, output_filename, source_pdf):
    """Layout-aware citation renderer that safely validates source file paths."""
    if not source_pdf or not os.path.exists(source_pdf):
        return None

    try:
        doc = pymupdf.open(source_pdf)
        page_index = int(page_num) - 1

        if page_index < 0 or page_index >= len(doc):
            doc.close()
            return None

        page = doc[page_index]
        page_rect = page.rect
        valid_blocks = []
        blocks = page.get_text("blocks")

        for b in blocks:
            bx0, by0, bx1, by1, btext, bno, btype = b
            if btype == 0 and by0 > 50 and by1 < (page_rect.height - 50):
                valid_blocks.append(b)

        clean_chunk = " ".join(text_chunk.split())
        words = clean_chunk.split()
        phrases = [" ".join(words[i:i+4]) for i in range(0, len(words), 4)]

        highlight_drawn = False
        for phrase in phrases:
            if len(phrase) < 10:
                continue

            text_instances = page.search_for(phrase)
            for inst in text_instances:
                inst_y = (inst.y0 + inst.y1) / 2
                is_in_valid_margin = any(b[1] <= inst_y <= b[3] for b in valid_blocks)

                if is_in_valid_margin or len(text_instances) == 1:
                    annot = page.add_highlight_annot(inst)
                    annot.set_colors(stroke=(1, 0.9, 0))
                    annot.update()
                    highlight_drawn = True

        if not highlight_drawn:
            for phrase in phrases[:2]:
                if len(phrase) >= 10:
                    for inst in page.search_for(phrase):
                        annot = page.add_highlight_annot(inst)
                        annot.set_colors(stroke=(1, 0.9, 0))
                        annot.update()

        os.makedirs("data/images", exist_ok=True)
        output_path = f"data/images/{output_filename}"

        pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2))
        pix.save(output_path)
        doc.close()

        return output_path
    except Exception as e:
        print(f"⚠️ Citation Render Error: {e}")
        return None


# 3. Define Workflow Nodes
def retrieve_node(state: AgentState):
    """Retrieves top text chunks and matching embedded figures across all active documents in Qdrant."""
    text_hits = search_evidence(state["claim"], limit_per_doc=5, item_type="text")
    image_hits = search_evidence(state["claim"], limit_per_doc=2, item_type="image")[:2]

    texts = []
    metadata = []
    image_paths = []

    print("\n--- 🔍 DEBUG: CONTEXT SENT TO LLM ---")
    for hit in text_hits:
        payload = getattr(hit, "payload", None) or {}
        chunk = payload.get("content", "")
        page_num = payload.get("page", "?")
        source_pdf = payload.get("source_file", "")
        doc_name = os.path.basename(source_pdf) if source_pdf else "Unknown Document"

        print(f"Loaded chunk from: {doc_name} (Page {page_num})")
        texts.append(f"Source: [{doc_name}, Page {page_num}]\nContent: {chunk}\n")

        metadata.append({
            "page": page_num,
            "source": source_pdf,
            "chunk": chunk,
            "doc_name": doc_name
        })

    for hit in image_hits:
        payload = getattr(hit, "payload", None) or {}
        fig_path = payload.get("image_path", "")
        if not fig_path or not os.path.exists(fig_path):
            continue

        page_num = payload.get("page", "?")
        source_pdf = payload.get("source_file", "")
        doc_name = os.path.basename(source_pdf) if source_pdf else "Unknown Document"
        fig_context = payload.get("content", "")

        print(f"Loaded figure from: {doc_name} (Page {page_num}) -> {fig_path}")
        image_paths.append(fig_path)
        texts.append(
            f"Source: [{doc_name}, Page {page_num}] (Attached Visual Figure: {os.path.basename(fig_path)})\n"
            f"Surrounding Page Context: {fig_context}\n"
        )
        metadata.append({
            "page": page_num,
            "source": source_pdf,
            "chunk": fig_context,
            "doc_name": doc_name
        })
    print("--------------------------------------\n")

    return {
        "text_context": texts,
        "web_context": [],
        "retrieved_metadata": metadata,
        "image_context": image_paths
    }


def grade_evidence_node(state: AgentState):
    """Evaluates if local PDF context is sufficient, ONLY when web search is explicitly permitted."""
    if not state.get("allow_web_search", False):
        return {"needs_web_search": False}

    claim = state["claim"]
    context = "\n\n".join(state.get("text_context", []))

    if not context.strip() and not state.get("image_context"):
        return {"needs_web_search": True}

    prompt = f"""You are a strict debate evidence evaluator.
Claim: {claim}

Retrieved Evidence Context:
{context}

Does the retrieved evidence context contain sufficient, specific facts to evaluate or verify this claim?
Respond strictly with ONLY 'YES' or 'NO'."""

    response_text = call_gemini(prompt, image_paths=state.get("image_context", [])).strip().upper()
    needs_search = "NO" in response_text

    return {"needs_web_search": needs_search}


def web_search_node(state: AgentState):
    """Fetches external web snippets into an isolated channel without polluting PDF citations."""
    claim = state["claim"]
    web_texts = []

    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(claim, max_results=3))
            for r in results:
                title = r.get("title", "Web Source")
                web_texts.append(f"Source: [Web: {title}]\nContent: {r['body']}\n")
    except Exception as e:
        print(f"⚠️ [WEB SEARCH WARNING] Skipped due to error: {e}")

    return {"web_context": web_texts}


def generate_verdict_node(state: AgentState):
    """Builds the deterministic prompt from isolated PDF (text + attached figures) and optional Web contexts."""
    claim = state["claim"]
    doc_context = "\n\n".join(state.get("text_context", []))
    web_context = "\n\n".join(state.get("web_context", []))
    attached_images = state.get("image_context", [])

    if not doc_context.strip():
        doc_context = "No relevant evidence found in uploaded PDF documents."

    visual_note = ""
    if attached_images:
        visual_note = (
            "\nNOTE: Relevant figures/charts from the PDFs are attached to this request. "
            "Inspect their plotted values, labels, and trends directly alongside the text, and cite them using [filename.pdf, Page X].\n"
        )

    web_section = ""
    if web_context.strip():
        web_section = f"""
### EXTERNAL WEB EVIDENCE (Cite strictly as [Web: Source Title], NEVER assign page numbers):
{web_context}
"""

    prompt = f"""You are an elite, impartial RAG Validation Engine.
Your task is to evaluate the CLAIM against the provided MULTI-DOCUMENT CONTEXT.

CRITICAL INSTRUCTIONS:
1. You MUST cross-reference evidence from different source files if they are present in the context (e.g., comparing [test1.pdf] with [test2.pdf]).
2. Quote exactly from the text (or state the exact figure metric) and cite PDF sources using this exact format: [filename.pdf, Page X]. Never invent filenames or page numbers.
3. Identify if the claim is SUPPORTED, REFUTED, or INCONCLUSIVE based strictly on the provided context. If no context supports or refutes the claim, output INCONCLUSIVE.
4. Output your response EXACTLY in this strict format:

### SUPPORTING EVIDENCE
- As stated in [filename.pdf, Page X]: "exact quote here" (or "- None found in the provided context.")

### REFUTING EVIDENCE
- As stated in [filename.pdf, Page Y]: "exact quote here" (or "- None found in the provided context.")

### FINAL VERDICT
[SUPPORTED/REFUTED/INCONCLUSIVE]. A concise 1-sentence synthesis comparing the findings across the documents.

CLAIM: {claim}
{visual_note}
### UPLOADED DOCUMENT CONTEXT:
{doc_context}
{web_section}"""

    return {
        "final_prompt": prompt,
        "final_response": "STREAM_DELEGATED",
        "image_context": attached_images
    }


# 4. Conditional Routing Logic
def decide_next_step(state: AgentState):
    if state.get("allow_web_search", False) and state.get("needs_web_search", False):
        return "web_search"
    return "generate_verdict"


# 5. Build LangGraph Workflow Graph
workflow = StateGraph(AgentState)

workflow.add_node("retrieve", retrieve_node)
workflow.add_node("grade_evidence", grade_evidence_node)
workflow.add_node("web_search", web_search_node)
workflow.add_node("generate_verdict", generate_verdict_node)

workflow.set_entry_point("retrieve")
workflow.add_edge("retrieve", "grade_evidence")

workflow.add_conditional_edges(
    "grade_evidence",
    decide_next_step,
    {
        "web_search": "web_search",
        "generate_verdict": "generate_verdict"
    }
)

workflow.add_edge("web_search", "generate_verdict")
workflow.add_edge("generate_verdict", END)

app = workflow.compile()


def run_debate_agent(claim: str, allow_web_search: bool = False) -> dict:
    """Entry point for the FastAPI backend to execute the LangGraph."""
    initial_state = {
        "claim": claim,
        "allow_web_search": allow_web_search,
        "text_context": [],
        "web_context": [],
        "retrieved_metadata": [],
        "image_context": [],
        "needs_web_search": False,
        "final_prompt": "",
        "final_response": ""
    }
    output = app.invoke(initial_state)
    return {
        "verdict": output["final_response"],
        "retrieved_images": output["image_context"],
        "retrieved_texts": output["text_context"]
    }
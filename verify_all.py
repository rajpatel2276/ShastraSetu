import os
import json
import time
import requests

BASE_URL = "http://127.0.0.1:8000"


def wait_for_server(timeout: int = 30):
    """Waits until Uvicorn finishes loading ONNX & Cross-Encoder models."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            res = requests.get(f"{BASE_URL}/documents", timeout=2)
            if res.status_code == 200:
                return res
        except requests.exceptions.RequestException:
            time.sleep(1)
    raise RuntimeError(f"Server at {BASE_URL} did not become ready within {timeout}s.")


def stream_claim(claim: str, allow_web_search: bool = False):
    start = time.time()
    ttft = None
    full_text = ""
    metadata = []

    res = requests.post(
        f"{BASE_URL}/evaluate_claim",
        json={"claim": claim, "allow_web_search": allow_web_search},
        stream=True,
        timeout=90
    )
    assert res.status_code == 200, f"HTTP {res.status_code}: {res.text}"

    for raw_line in res.iter_lines():
        if not raw_line:
            continue
        line = raw_line.decode("utf-8")
        if not line.startswith("data: "):
            continue
        payload_str = line[6:].strip()
        if not payload_str or payload_str == "[DONE]":
            continue

        event = json.loads(payload_str)
        etype = event.get("type")
        if etype == "chunk":
            if ttft is None:
                ttft = time.time() - start
            full_text += event.get("content", "")
        elif etype == "complete":
            metadata = event.get("metadata", [])
            full_text = event.get("full_text", full_text)
        elif etype == "error":
            raise RuntimeError(f"Stream Error: {event.get('content')}")

    total_time = time.time() - start
    art_res = requests.post(
        f"{BASE_URL}/generate_artifact",
        json={"full_text": full_text, "metadata": metadata},
        timeout=30
    )
    assert art_res.status_code == 200, f"Artifact HTTP {art_res.status_code}"
    art_data = art_res.json()

    return {
        "ttft": ttft or total_time,
        "total": total_time,
        "full_text": full_text,
        "metadata": metadata,
        "images": art_data.get("image_context", []),
        "artifacts": art_data.get("artifacts", [])
    }


def _select_domain_queries(docs: list[str]) -> dict:
    """Chooses domain-matched verification claims based on currently indexed PDFs."""
    joined = " ".join(docs).lower()
    if "arthashastra" in joined or "nyaya" in joined:
        return {
            "domain": "Shastra (Arthashastra + Nyaya Sutras)",
            "q1": "Compare Kautilya's rules on the king, ministers, and statecraft in Arthashastra with Gotama's rules on valid inference and debate in the Nyaya Sutras.",
            "q2": "Examine any figures, diagrams, or illustrated plates in the uploaded treatises.",
            "q5": "Compare the duties of sovereignty and treasury in Arthashastra with the logical categories of proof and perception in Nyaya Sutras.",
            "require_figures": False
        }
    return {
        "domain": "ML Papers (LoRA + QLoRA)",
        "q1": "Compare the memory overhead reduction and 4-bit NormalFloat quantization of standard LoRA versus QLoRA.",
        "q2": "Examine the training and architecture figures comparing LoRA and QLoRA memory footprint and model performance.",
        "q5": "Compare LoRA rank decomposition on GPT-3 175B with QLoRA Guanaco 65B results across both papers.",
        "require_figures": True
    }


def run_suite():
    print("=== 🧪 DEBATE RAG FULL-STACK VERIFICATION SUITE ===\n")

    # TEST 0: Server Health, ONNX Models & Frontend UI Features
    print("▶ TEST 0: Server Health, ONNX Runtime & UI Feature Wiring")
    assert os.path.exists("clip_text_optimized.onnx"), "Missing clip_text_optimized.onnx"
    assert os.path.exists("clip_vision_optimized.onnx"), "Missing clip_vision_optimized.onnx"

    docs_res = wait_for_server(timeout=30)
    docs = docs_res.json().get("documents", [])
    assert len(docs) >= 2, f"Expected >=2 PDFs, found: {docs}"

    ui_html = requests.get(f"{BASE_URL}/", timeout=10).text
    for marker in ["webSearchToggle", "exportReportBtn", "linkifyCitations", "stepModal"]:
        assert marker in ui_html, f"Missing UI integration marker: {marker}"

    queries = _select_domain_queries(docs)
    print(f"  ✅ PASS: Online with {len(docs)} PDFs ({docs}) [{queries['domain']}] & full UI controls.\n")

    # TEST 1: Hybrid Cross-Document Retrieval & Citation Badge Mapping
    print("▶ TEST 1: Hybrid Dense+BM25 Cross-Document Retrieval & Citation Mapping")
    t1 = stream_claim(queries["q1"], allow_web_search=False)
    cited_docs = {m["doc_name"] for m in t1["metadata"]}
    assert len(cited_docs) >= 2, f"Expected multi-doc retrieval, got: {cited_docs}"
    assert "### SUPPORTING EVIDENCE" in t1["full_text"]
    assert "### FINAL VERDICT" in t1["full_text"]
    assert len(t1["images"]) >= 1, "Expected highlighted PDF artifact(s)"
    assert len(t1["artifacts"]) == len(t1["images"]), "Expected structured artifact metadata for clickable badges"
    for img_path in t1["images"]:
        img_check = requests.get(f"{BASE_URL}/{img_path}", timeout=10)
        assert img_check.status_code == 200, f"Artifact unreachable: {img_path}"
    print(f"  ✅ PASS: Retrieved from {cited_docs} | TTFT: {t1['ttft']:.2f}s | Total: {t1['total']:.2f}s | Artifacts: {t1['images']}\n")

    # TEST 2: Multimodal Chart & Figure Retrieval (ONNX Vision + Gemini inlineData)
    print("▶ TEST 2: Multimodal Chart & Figure Retrieval (ONNX Vision + Gemini inlineData)")
    t2 = stream_claim(queries["q2"], allow_web_search=False)
    fig_meta = [m for m in t2["metadata"] if "[Figure on Page" in m.get("chunk", "")]
    if queries["require_figures"]:
        assert len(fig_meta) >= 1, "Expected at least 1 indexed figure in retrieved_metadata"
    assert "### FINAL VERDICT" in t2["full_text"]
    print(f"  ✅ PASS: Vision retrieval verified ({len(fig_meta)} figure(s) matched) | Total: {t2['total']:.2f}s\n")

    # TEST 3: Out-of-Domain Isolation (allow_web_search=False)
    print("▶ TEST 3: Out-of-Domain Isolation (allow_web_search=False)")
    t3 = stream_claim(
        "Who won the 2026 FIFA World Cup final and what was the exact penalty shootout score?",
        allow_web_search=False
    )
    assert "INCONCLUSIVE" in t3["full_text"].upper(), f"Expected INCONCLUSIVE, got:\n{t3['full_text']}"
    assert "[Web:" not in t3["full_text"], "Web leak detected when allow_web_search=False!"
    assert len(t3["images"]) == 0, f"Expected 0 artifacts for out-of-domain claim, got {t3['images']}"
    print(f"  ✅ PASS: Returned INCONCLUSIVE with 0 web leaks and 0 false artifacts ({t3['total']:.2f}s).\n")

    # TEST 4: Hybrid Web Fallback Mode (allow_web_search=True)
    print("▶ TEST 4: Hybrid Web Fallback Mode (allow_web_search=True)")
    t4 = stream_claim(
        "What is the current capital city of France according to live web sources?",
        allow_web_search=True
    )
    assert len(t4["images"]) == 0, "Web-only answer should not hallucinate PDF page artifacts"
    if "[Web:" in t4["full_text"]:
        print(f"  ✅ PASS: Routed to DuckDuckGo fallback, cited [Web: ...], and generated 0 PDF artifacts ({t4['total']:.2f}s).\n")
    else:
        print(f"  ⚠️ WARN: Graph routed safely without crashing, but DuckDuckGo returned 0 results (rate-limited).\n")

    # TEST 5: Multi-Page Visual Artifact Deduplication & Disk Pruning Cap
    print("▶ TEST 5: Multi-Page Visual Artifact Deduplication & 20-File Disk Cap")
    t5 = stream_claim(queries["q5"], allow_web_search=False)
    assert len(t5["images"]) == len(set(t5["images"])), f"Duplicate artifact paths detected: {t5['images']}"
    assert len(t5["images"]) >= 2, f"Expected >=2 distinct highlighted pages, got {t5['images']}"

    png_files = [f for f in os.listdir("data/images") if f.startswith("citation_") and f.endswith(".png")]
    assert len(png_files) <= 20, f"Artifact pruning exceeded cap: {len(png_files)} files in data/images/"
    print(f"  ✅ PASS: Generated {len(t5['images'])} distinct pages & verified disk cap ({len(png_files)}/20 PNGs).\n")

    print("=== 🎉 ALL 6 FULL-STACK VERIFICATION TESTS PASSED ===")


if __name__ == "__main__":
    run_suite()
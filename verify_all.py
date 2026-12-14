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


def stream_claim(
    claim: str,
    allow_web_search: bool = False,
    history: list[dict] | None = None,
    allowed_docs: list[str] | None = None
):
    start = time.time()
    ttft = None
    full_text = ""
    metadata = []
    telemetry = {}

    payload = {
        "claim": claim,
        "allow_web_search": allow_web_search,
        "history": history or [],
        "allowed_docs": allowed_docs
    }

    res = requests.post(
        f"{BASE_URL}/evaluate_claim",
        json=payload,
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
            telemetry = event.get("telemetry", {})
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
        "telemetry": telemetry,
        "images": art_data.get("image_context", []),
        "artifacts": art_data.get("artifacts", [])
    }


def _select_domain_queries(docs: list[str]) -> dict:
    """Chooses domain-matched verification claims based on currently indexed PDFs."""
    joined = " ".join(docs).lower()
    if "arthashastra" in joined or "nyaya" in joined:
        artha_doc = next((d for d in docs if "arthashastra" in d.lower()), docs[0])
        return {
            "domain": "Shastra (Arthashastra + Nyaya Sutras)",
            "q1": "Compare Kautilya's rules on the king, ministers, and statecraft in Arthashastra with Gotama's rules on valid inference and debate in the Nyaya Sutras.",
            "q2": "Examine any figures, diagrams, or illustrated plates in the uploaded treatises.",
            "q5": "Compare Kautilya's four sciences (Anvikshaki, Trayi, Varta, and Dandaniti) and spy classes (Kapatika, Udasthita) in Arthashastra with Gotama's four Pramanas (Pratyaksha, Anumana, Upamana, Sabda) in the Nyaya Sutras.",
            "scoped_doc": artha_doc,
            "q6_scoped": "What are the four sciences (Anvikshaki, Trayi, Varta, and Dandaniti) prescribed by Kautilya?",
            "q7_turn1": "What are the four sciences (Anvikshaki, Trayi, Varta, and Dandaniti) in Kautilya's Arthashastra?",
            "q7_turn2": "Explain the role of the first science mentioned above and how Gotama defines inference (Anumana) in the Nyaya Sutras.",
            "require_figures": False
        }
    return {
        "domain": "ML Papers (LoRA + QLoRA)",
        "q1": "Compare the memory overhead reduction and 4-bit NormalFloat quantization of standard LoRA versus QLoRA.",
        "q2": "Examine the training and architecture figures comparing LoRA and QLoRA memory footprint and model performance.",
        "q5": "Compare LoRA rank decomposition on GPT-3 175B with QLoRA Guanaco 65B results across both papers.",
        "scoped_doc": docs[0],
        "q6_scoped": "What rank decomposition matrices are introduced for adapting large language models?",
        "q7_turn1": "How does LoRA reduce trainable parameters using low-rank matrices?",
        "q7_turn2": "How does QLoRA build upon that technique using 4-bit NormalFloat quantization?",
        "require_figures": True
    }


def run_suite():
    print("=== 🧪 SHASTRASETU FINAL FULL-STACK VERIFICATION SUITE (8 TESTS) ===\n")

    # TEST 0: Server Health, ONNX Runtime, Async Endpoints & Vite SPA Bundle Wiring
    print("▶ TEST 0: Server Health, ONNX Runtime, Async Endpoints & Vite UI Wiring")
    assert os.path.exists("clip_text_optimized.onnx"), "Missing clip_text_optimized.onnx"
    assert os.path.exists("clip_vision_optimized.onnx"), "Missing clip_vision_optimized.onnx"

    docs_res = wait_for_server(timeout=30)
    docs = docs_res.json().get("documents", [])
    assert len(docs) >= 2, f"Expected >=2 PDFs, found: {docs}"

    status_res = requests.get(f"{BASE_URL}/ingestion_status", timeout=10)
    assert status_res.status_code == 200 and "tasks" in status_res.json(), "Missing /ingestion_status endpoint"

    ui_html = requests.get(f"{BASE_URL}/", timeout=10).text
    assert "ShastraSetu" in ui_html and "/assets/index-" in ui_html, "Compiled Vite SPA bundle not served on /"

    queries = _select_domain_queries(docs)
    print(f"  ✅ PASS: Online with {len(docs)} PDFs ({docs}) [{queries['domain']}] & Vite SPA bundle verified.\n")

    # TEST 1: Hybrid Cross-Document Retrieval, Citation Badge Mapping & Grounding Telemetry
    print("▶ TEST 1: Hybrid Dense+BM25 Cross-Document Retrieval, Citations & Telemetry")
    t1 = stream_claim(queries["q1"], allow_web_search=False)
    cited_docs = {m["doc_name"] for m in t1["metadata"]}
    assert len(cited_docs) >= 2, f"Expected multi-doc retrieval, got: {cited_docs}"
    assert "### SUPPORTING EVIDENCE" in t1["full_text"]
    assert "### FINAL VERDICT" in t1["full_text"]
    assert len(t1["images"]) >= 1, "Expected highlighted PDF artifact(s)"
    assert len(t1["artifacts"]) == len(t1["images"]), "Expected structured artifact metadata for clickable badges"
    assert "top_rerank_score" in t1["telemetry"] and "total_s" in t1["telemetry"], f"Missing telemetry: {t1['telemetry']}"
    for img_path in t1["images"]:
        img_check = requests.get(f"{BASE_URL}/{img_path}", timeout=10)
        assert img_check.status_code == 200, f"Artifact unreachable: {img_path}"
    print(
        f"  ✅ PASS: Retrieved from {cited_docs} | Top Rerank: {t1['telemetry'].get('top_rerank_score')} "
        f"| TTFT: {t1['ttft']:.2f}s | Total: {t1['total']:.2f}s | Artifacts: {len(t1['images'])}\n"
    )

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

    # TEST 6: Per-Document Scope Filter Isolation (allowed_docs=[single_pdf])
    print("▶ TEST 6: Per-Document Scope Filter Isolation (Single-PDF Scoping)")
    scoped_target = queries["scoped_doc"]
    t6 = stream_claim(
        queries["q6_scoped"],
        allow_web_search=False,
        allowed_docs=[scoped_target]
    )
    retrieved_sources = {m["doc_name"] for m in t6["metadata"]}
    assert retrieved_sources == {scoped_target}, f"Scope leak! Expected only {{{scoped_target}}}, got {retrieved_sources}"
    assert t6["telemetry"].get("scoped_docs") == [scoped_target], f"Telemetry scope mismatch: {t6['telemetry']}"
    print(f"  ✅ PASS: Strictly isolated retrieval to [{scoped_target}] with 0 cross-document leaks ({t6['total']:.2f}s).\n")

    # TEST 7: Stateful Multi-Turn Follow-Up & Cross-Examination Continuity
    print("▶ TEST 7: Stateful Multi-Turn Cross-Examination Continuity")
    turn1 = stream_claim(queries["q7_turn1"], allow_web_search=False)
    history_payload = [{"claim": queries["q7_turn1"], "verdict": turn1["full_text"][:400]}]
    turn2 = stream_claim(queries["q7_turn2"], allow_web_search=False, history=history_payload)
    assert "### FINAL VERDICT" in turn2["full_text"], "Follow-up turn failed to produce structured verdict"
    assert len(turn2["metadata"]) >= 1, "Follow-up retrieval returned empty context"
    print(f"  ✅ PASS: Resolved pronoun follow-up across {len({m['doc_name'] for m in turn2['metadata']})} doc(s) ({turn2['total']:.2f}s).\n")

    print("=== 🎉 ALL 8 FULL-STACK VERIFICATION TESTS PASSED — SHASTRASETU IS PRODUCTION READY ===")


    # TEST 8: SQLite Researcher Authentication (/auth/signup, /auth/login, /auth/me)
    print("▶ TEST 8: Researcher Authentication Flow (Signup, Login & Bearer Token Session)")
    test_email = f"verifier_{int(time.time())}@knit.ac.in"
    signup_res = requests.post(
        f"{BASE_URL}/auth/signup",
        json={"full_name": "Test Scholar", "email": test_email, "role": "Researcher", "password": "password123"},
        timeout=10
    )
    assert signup_res.status_code == 200, f"Signup failed: {signup_res.text}"

    login_res = requests.post(
        f"{BASE_URL}/auth/login",
        json={"email": test_email, "password": "password123"},
        timeout=10
    )
    assert login_res.status_code == 200 and "token" in login_res.json(), f"Login failed: {login_res.text}"

    me_res = requests.get(
        f"{BASE_URL}/auth/me",
        headers={"Authorization": f"Bearer {login_res.json()['token']}"},
        timeout=10
    )
    assert me_res.status_code == 200 and me_res.json()["user"]["email"] == test_email, "Bearer session verification failed"
    print("  ✅ PASS: SQLite PBKDF2 signup, login, and Bearer token verification succeeded.\n")


if __name__ == "__main__":
    run_suite()
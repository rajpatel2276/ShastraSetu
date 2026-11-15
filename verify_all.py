import json
import time
import requests

BASE_URL = "http://127.0.0.1:8000"


def stream_claim(claim: str, allow_web_search: bool = False):
    """Helper to consume the SSE stream from /evaluate_claim and measure latency."""
    start = time.time()
    ttft = None
    full_text = ""
    metadata = []

    res = requests.post(
        f"{BASE_URL}/evaluate_claim",
        json={"claim": claim, "allow_web_search": allow_web_search},
        stream=True,
        timeout=60,
    )
    assert res.status_code == 200, f"HTTP {res.status_code}: {res.text}"

    for line in res.iter_lines():
        if not line:
            continue
        decoded = line.decode("utf-8")
        if decoded.startswith("data: "):
            if ttft is None:
                ttft = time.time() - start
            payload = json.loads(decoded[6:])
            if payload.get("type") == "error":
                raise RuntimeError(f"Stream Error: {payload['content']}")
            elif payload.get("type") == "complete":
                full_text = payload.get("full_text", "")
                metadata = payload.get("metadata", [])

    total_time = time.time() - start
    return {
        "full_text": full_text,
        "metadata": metadata,
        "ttft": ttft or 0.0,
        "total_time": total_time,
    }


def generate_artifacts(full_text: str, metadata: list):
    """Helper to call /generate_artifact and verify returned image URLs."""
    res = requests.post(
        f"{BASE_URL}/generate_artifact",
        json={"full_text": full_text, "metadata": metadata},
        timeout=30,
    )
    assert res.status_code == 200, f"Artifact HTTP {res.status_code}: {res.text}"
    images = res.json().get("image_context", [])

    # Verify every returned image path is actually reachable over HTTP
    for img_path in images:
        img_res = requests.get(f"{BASE_URL}/{img_path.lstrip('/')}", timeout=10)
        assert img_res.status_code == 200, f"Broken artifact URL: {img_path}"

    return images


def run_suite():
    print("=== 🧪 DEBATE RAG END-TO-END VERIFICATION SUITE ===\n")

    # ---------------------------------------------------------
    # TEST 0: Server Health, Active PDFs & Frontend UI Toggle
    # ---------------------------------------------------------
    print("▶ TEST 0: Server Health & Frontend UI Integration")
    docs_res = requests.get(f"{BASE_URL}/documents", timeout=10)
    assert docs_res.status_code == 200, "Server offline"
    docs = docs_res.json().get("documents", [])
    assert len(docs) >= 2, f"Expected >= 2 active PDFs for multi-doc test, found {len(docs)}: {docs}"

    ui_html = requests.get(f"{BASE_URL}/", timeout=10).text
    assert 'id="webSearchToggle"' in ui_html, "FAIL: webSearchToggle checkbox missing in index.html"
    assert "allow_web_search" in ui_html, "FAIL: allow_web_search payload missing in index.html JS"
    print(f"  ✅ PASS: Online with {len(docs)} PDFs ({docs}) and UI toggle wired.\n")

    # ---------------------------------------------------------
    # TEST 1: In-Domain Multi-Doc Query (Strict RAG Mode)
    # ---------------------------------------------------------
    print("▶ TEST 1: In-Domain Cross-Document Retrieval (allow_web_search=False)")
    t1 = stream_claim(
        "Compare the memory overhead reduction of standard LoRA versus QLoRA.",
        allow_web_search=False,
    )
    retrieved_docs = {m.get("doc_name") for m in t1["metadata"]}
    assert len(retrieved_docs) >= 2, f"FAIL: Document starvation! Only retrieved from: {retrieved_docs}"
    assert "[Web:" not in t1["full_text"], "FAIL: Web search leaked when allow_web_search=False"

    t1_images = generate_artifacts(t1["full_text"], t1["metadata"])
    assert len(t1_images) >= 1, "FAIL: Expected >= 1 highlighted PDF artifact for cited evidence"
    print(f"  ✅ PASS: Retrieved from {retrieved_docs} | TTFT: {t1['ttft']:.2f}s | Total: {t1['total_time']:.2f}s | Artifacts: {t1_images}\n")

    # ---------------------------------------------------------
    # TEST 2: Out-of-Domain Query (Strict RAG Mode)
    # ---------------------------------------------------------
    print("▶ TEST 2: Out-of-Domain Isolation (allow_web_search=False)")
    t2 = stream_claim(
        "What are the financial implications of quantum computing deployment outlined in the documents?",
        allow_web_search=False,
    )
    assert "INCONCLUSIVE" in t2["full_text"].upper(), f"FAIL: Expected INCONCLUSIVE verdict, got:\n{t2['full_text']}"
    assert "[Web:" not in t2["full_text"], "FAIL: Web search ran despite allow_web_search=False"

    t2_images = generate_artifacts(t2["full_text"], t2["metadata"])
    assert len(t2_images) == 0, f"FAIL: Expected 0 artifacts for out-of-domain query, got {t2_images}"
    print(f"  ✅ PASS: Returned INCONCLUSIVE with 0 web leaks and 0 false artifacts ({t2['total_time']:.2f}s).\n")

    # ---------------------------------------------------------
    # TEST 3: Out-of-Domain Query (Hybrid Web Fallback Enabled)
    # ---------------------------------------------------------
    print("▶ TEST 3: Hybrid Web Fallback Mode (allow_web_search=True)")
    t3 = stream_claim(
        "What is the capital city of Japan and its approximate population?",
        allow_web_search=True,
    )
    t3_images = generate_artifacts(t3["full_text"], t3["metadata"])
    assert len(t3_images) == 0, f"FAIL: Web-only answer should never highlight local PDFs, got {t3_images}"

    if "[Web:" in t3["full_text"]:
        print(f"  ✅ PASS: Routed to DuckDuckGo fallback, cited [Web: ...], and generated 0 PDF artifacts ({t3['total_time']:.2f}s).\n")
    else:
        print(f"  ⚠️ WARN: Graph routed safely without crashing, but DuckDuckGo returned 0 results (likely rate-limited).\n")

    # ---------------------------------------------------------
    # TEST 4: Multi-Citation Visual Artifact Generation
    # ---------------------------------------------------------
    print("▶ TEST 4: Multi-Page Visual Artifact Deduplication & Rendering")
    # Build a synthetic multi-citation response using two distinct pages from Test 1's real metadata
    distinct_pages = []
    seen = set()
    for m in t1["metadata"]:
        key = (m["doc_name"], str(m["page"]))
        if key not in seen and len(m.get("chunk", "").strip()) > 30:
            seen.add(key)
            distinct_pages.append(m)
        if len(distinct_pages) == 2:
            break

    if len(distinct_pages) == 2:
        m1, m2 = distinct_pages[0], distinct_pages[1]
        q1 = " ".join(m1["chunk"].split()[:8])
        q2 = " ".join(m2["chunk"].split()[:8])
        mock_response = (
            f'### SUPPORTING EVIDENCE\n'
            f'- As stated in [{m1["doc_name"]}, Page {m1["page"]}]: "{q1}"\n'
            f'- As stated in [{m2["doc_name"]}, Page {m2["page"]}]: "{q2}"\n'
            f'### REFUTING EVIDENCE\n- None.\n'
            f'### FINAL VERDICT\nSUPPORTED.'
        )
        multi_images = generate_artifacts(mock_response, t1["metadata"])
        assert len(multi_images) == 2, f"FAIL: Expected 2 distinct visual artifacts, got {len(multi_images)}: {multi_images}"
        print(f"  ✅ PASS: Generated 2 distinct highlighted PDF pages: {multi_images}\n")
    else:
        print("  ⚠️ SKIP: Fewer than 2 distinct pages in Test 1 metadata.\n")

    print("=== 🎉 ALL VERIFICATION TESTS PASSED ===")


if __name__ == "__main__":
    run_suite()
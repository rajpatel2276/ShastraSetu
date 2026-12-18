import time
from retrieve import search_evidence

BENCHMARK = [
    {
        "query": "What are the four sciences Anvikshaki Trayi Varta Dandaniti according to Kautilya?",
        "expected_doc": "Kautilya's_Arthashastra_R_Shamasastri.pdf",
        "expected_keywords": ["anvikshaki", "trayi", "varta", "dandaniti"],
    },
    {
        "query": "How do the Nyaya Sutras define perception Pratyaksha and inference Anumana?",
        "expected_doc": "2015.22382.The-Nyaya-Sutras-Of-Gotama_text.pdf",
        "expected_keywords": ["perception", "inference", "pramanas"],
    },
    {
        "query": "What is the role of spies and secret agents in Kautilya's statecraft?",
        "expected_doc": "Kautilya's_Arthashastra_R_Shamasastri.pdf",
        "expected_keywords": ["spies", "king", "minister"],
    },
    {
        "query": "What are the five members of a Nyaya syllogism?",
        "expected_doc": "2015.22382.The-Nyaya-Sutras-Of-Gotama_text.pdf",
        "expected_keywords": ["proposition", "reason", "example"],
    },
]

def run_eval():
    hits = 0
    rr_sum = 0.0
    total_ms = 0.0

    for item in BENCHMARK:
        t0 = time.time()
        results = search_evidence(item["query"], limit_per_doc=5, item_type="text", owner_id="shared")
        elapsed_ms = (time.time() - t0) * 1000
        total_ms += elapsed_ms

        rank_found = None
        for idx, pt in enumerate(results, start=1):
            payload = getattr(pt, "payload", {}) or {}
            src = payload.get("source_file", "")
            content = payload.get("content", "").lower()
            if item["expected_doc"] in src and any(kw in content for kw in item["expected_keywords"]):
                rank_found = idx
                break

        if rank_found is not None:
            hits += 1
            rr_sum += 1.0 / rank_found
            print(f"✅ HIT @ rank {rank_found} ({elapsed_ms:.0f}ms) | {item['query'][:60]}...")
        else:
            print(f"❌ MISS ({elapsed_ms:.0f}ms) | {item['query'][:60]}...")

    n = len(BENCHMARK)
    print("\n--- RETRIEVAL METRICS ---")
    print(f"Recall@5 : {hits}/{n} ({(hits/n)*100:.1f}%)")
    print(f"MRR      : {rr_sum/n:.3f}")
    print(f"Avg Time : {total_ms/n:.0f}ms/query")

if __name__ == "__main__":
    run_eval()

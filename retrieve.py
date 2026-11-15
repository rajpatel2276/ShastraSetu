import os
import re
import math
import warnings
from collections import Counter
import onnxruntime as ort
from transformers import CLIPProcessor
from sentence_transformers import CrossEncoder
from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchValue

warnings.filterwarnings("ignore")

# 1. Initialize ONNX Text Encoder on CPU (0 VRAM overhead, ~30ms latency)
model_id = "openai/clip-vit-base-patch32"
processor = CLIPProcessor.from_pretrained(model_id)
ort_session = ort.InferenceSession(
    "clip_text_optimized.onnx",
    providers=["CPUExecutionProvider"]
)

# 2. Initialize Cross-Encoder Reranker on CPU
reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2", max_length=512, device="cpu")

# 3. Initialize Qdrant
client = QdrantClient(path="./qdrant_data")
collection_name = "debate_evidence"


def _tokenize(text: str) -> list[str]:
    """Alphanumeric tokenizer preserving numbers, acronyms, and model identifiers."""
    return re.findall(r"[a-z0-9]+", text.lower())


def _get_content(point) -> str:
    payload = getattr(point, "payload", None) or {}
    return str(payload.get("content", "")).strip()


def _bm25_rank_points(query: str, points: list, k1: float = 1.5, b: float = 0.75) -> list:
    """Zero-dependency BM25Okapi scorer scanning full 800-char chunks (bypasses CLIP's 77-token limit)."""
    if not points:
        return []

    query_tokens = _tokenize(query)
    if not query_tokens:
        return []

    tokenized_docs = [_tokenize(_get_content(p)) for p in points]
    num_docs = len(tokenized_docs)
    avg_dl = sum(len(doc) for doc in tokenized_docs) / max(num_docs, 1)

    doc_freqs = Counter()
    for doc in tokenized_docs:
        for term in set(doc):
            doc_freqs[term] += 1

    scored = []
    for point, doc_tokens in zip(points, tokenized_docs):
        doc_len = len(doc_tokens)
        if doc_len == 0:
            continue
        term_counts = Counter(doc_tokens)
        score = 0.0
        for term in query_tokens:
            if term not in term_counts:
                continue
            df = doc_freqs[term]
            idf = math.log(1.0 + (num_docs - df + 0.5) / (df + 0.5))
            tf = term_counts[term]
            denom = tf + k1 * (1.0 - b + b * (doc_len / max(avg_dl, 1e-6)))
            score += idf * ((tf * (k1 + 1.0)) / denom)
        if score > 0.0:
            scored.append((score, point))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [point for _, point in scored]


def _rrf_fuse(dense_points: list, lexical_points: list, k: int = 60) -> list:
    """Reciprocal Rank Fusion merging semantic CLIP ranks with full-chunk BM25 lexical ranks."""
    rrf_scores = {}
    point_map = {}

    for rank, point in enumerate(dense_points):
        content = _get_content(point)
        if not content:
            continue
        rrf_scores[content] = rrf_scores.get(content, 0.0) + (1.0 / (k + rank + 1))
        point_map[content] = point

    for rank, point in enumerate(lexical_points):
        content = _get_content(point)
        if not content:
            continue
        rrf_scores[content] = rrf_scores.get(content, 0.0) + (1.0 / (k + rank + 1))
        if content not in point_map:
            point_map[content] = point

    fused_contents = sorted(rrf_scores.keys(), key=lambda c: rrf_scores[c], reverse=True)
    return [point_map[c] for c in fused_contents]


def embed_query(text: str) -> list[float]:
    """Generates a 512-dim embedding using ONNX Runtime on CPU."""
    onnx_inputs = processor(text=text, return_tensors="np", padding=True, truncation=True)
    ort_inputs = {
        "input_ids": onnx_inputs["input_ids"],
        "attention_mask": onnx_inputs["attention_mask"]
    }

    onnx_vector = ort_session.run(None, ort_inputs)[0]
    vector = [float(x) for x in onnx_vector.flatten().tolist()]

    if len(vector) > 512:
        vector = vector[:512]

    return vector


def search_evidence(query: str, limit_per_doc: int = 5, item_type=None):
    """Three-Stage Hybrid RAG: Dense + Full-Chunk BM25 -> RRF Fusion -> Cross-Encoder Reranking."""
    if not client.collection_exists(collection_name):
        return []

    query_vector = embed_query(query)
    candidate_limit = max(limit_per_doc * 3, 15)

    pdf_dir = "data/pdfs"
    active_docs = []
    if os.path.exists(pdf_dir):
        active_docs = [os.path.join(pdf_dir, f) for f in os.listdir(pdf_dir) if f.endswith(".pdf")]

    fused_candidates = []

    if not active_docs:
        dense_res = client.query_points(
            collection_name=collection_name,
            query=query_vector,
            limit=candidate_limit,
            with_payload=True
        ).points
        all_records, _ = client.scroll(collection_name=collection_name, limit=500, with_payload=True, with_vectors=False)
        lexical_res = _bm25_rank_points(query, all_records)[:candidate_limit]
        fused_candidates = _rrf_fuse(dense_res, lexical_res)[:candidate_limit]
    else:
        for doc_path in active_docs:
            doc_filter = Filter(must=[FieldCondition(key="source_file", match=MatchValue(value=doc_path))])

            # 1A. Dense ONNX CLIP search
            dense_pts = client.query_points(
                collection_name=collection_name,
                query=query_vector,
                limit=candidate_limit,
                with_payload=True,
                query_filter=doc_filter
            ).points

            # 1B. Full-chunk BM25 lexical search over all chunks in this PDF
            doc_records, _ = client.scroll(
                collection_name=collection_name,
                scroll_filter=doc_filter,
                limit=500,
                with_payload=True,
                with_vectors=False
            )
            lexical_pts = _bm25_rank_points(query, doc_records)[:candidate_limit]

            # 1C. Fuse both ranked lists per document before cross-encoder scoring
            fused_candidates.extend(_rrf_fuse(dense_pts, lexical_pts)[:candidate_limit])

    if not fused_candidates:
        return []

    # Deduplicate across documents
    seen_texts = set()
    unique_points = []
    for point in fused_candidates:
        content = _get_content(point)
        if content and content not in seen_texts:
            seen_texts.add(content)
            unique_points.append(point)

    if not unique_points:
        return []

    # Stage 2: Logical Cross-Encoder Reranking against full payload["content"]
    pairs = [[query, _get_content(point)] for point in unique_points]
    scores = reranker.predict(pairs)

    # Pair scores with points without mutating Pydantic Record objects (which lack .score)
    scored_points = [
        (float(score), point)
        for score, point in zip(scores, unique_points)
        if float(score) > -9.5
    ]
    if not scored_points:
        return []

    if not active_docs:
        scored_points.sort(key=lambda x: x[0], reverse=True)
        return [point for _, point in scored_points[:limit_per_doc]]

    per_doc_cap = 3 if len(active_docs) <= 2 else max(2, limit_per_doc // len(active_docs))
    balanced_scored = []
    for doc_path in active_docs:
        doc_items = [
            (score, point)
            for score, point in scored_points
            if (getattr(point, "payload", None) or {}).get("source_file") == doc_path
        ]
        doc_items.sort(key=lambda x: x[0], reverse=True)
        balanced_scored.extend(doc_items[:per_doc_cap])

    balanced_scored.sort(key=lambda x: x[0], reverse=True)
    return [point for _, point in balanced_scored]
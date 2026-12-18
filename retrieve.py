import os
import re
import math
import warnings
from collections import Counter
from PIL import Image
import onnxruntime as ort
from transformers import CLIPProcessor
from sentence_transformers import CrossEncoder
from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchValue

warnings.filterwarnings("ignore")

# 1. Initialize ONNX Text & Vision Encoders on CPU (0 VRAM overhead)
model_id = "openai/clip-vit-base-patch32"
processor = CLIPProcessor.from_pretrained(model_id)
ort_session = ort.InferenceSession(
    "clip_text_optimized.onnx",
    providers=["CPUExecutionProvider"]
)

vision_ort_session = (
    ort.InferenceSession("clip_vision_optimized.onnx", providers=["CPUExecutionProvider"])
    if os.path.exists("clip_vision_optimized.onnx")
    else None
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
    """Zero-dependency BM25Okapi scorer scanning full 800-char chunks."""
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


def _rrf_fuse(dense_points: list, lexical_points: list, k: int = 20) -> list:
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
    """Generates a 512-dim text embedding using ONNX Runtime on CPU."""
    onnx_inputs = processor(text=text, return_tensors="np", padding=True, truncation=True)
    ort_inputs = {
        "input_ids": onnx_inputs["input_ids"],
        "attention_mask": onnx_inputs["attention_mask"],
    }
    onnx_vector = ort_session.run(None, ort_inputs)[0]
    vector = [float(x) for x in onnx_vector.flatten().tolist()]
    return vector[:512]


def embed_image(image: Image.Image) -> list[float]:
    """Generates a 512-dim L2-normalized visual embedding using ONNX Runtime on CPU."""
    if vision_ort_session is None:
        raise RuntimeError("clip_vision_optimized.onnx not found. Run export_vision_onnx.py first.")

    rgb_image = image.convert("RGB")
    onnx_inputs = processor(images=rgb_image, return_tensors="np")
    onnx_vector = vision_ort_session.run(None, {"pixel_values": onnx_inputs["pixel_values"]})[0]
    vector = [float(x) for x in onnx_vector.flatten().tolist()]
    return vector[:512]


def _build_filter(
    doc_path: str | None = None,
    item_type: str | None = None,
    owner_id: str | None = None,
) -> Filter | None:
    must_conditions = []
    if doc_path:
        must_conditions.append(FieldCondition(key="source_file", match=MatchValue(value=doc_path)))
    if item_type:
        must_conditions.append(FieldCondition(key="type", match=MatchValue(value=item_type)))

    owner_should = [FieldCondition(key="owner_id", match=MatchValue(value="shared"))]
    if owner_id is not None and str(owner_id) != "shared":
        owner_should.append(FieldCondition(key="owner_id", match=MatchValue(value=str(owner_id))))
    must_conditions.append(Filter(should=owner_should))

    return Filter(must=must_conditions)


def list_accessible_doc_paths(owner_id: str | None = None) -> list[str]:
    """Returns full file paths from data/pdfs/shared plus data/pdfs/user_<owner_id>."""
    paths_by_name: dict[str, str] = {}

    shared_dir = "data/pdfs/shared"
    if os.path.exists(shared_dir):
        for f in sorted(os.listdir(shared_dir)):
            if f.endswith(".pdf"):
                paths_by_name[f] = os.path.join(shared_dir, f)

    if owner_id is not None and str(owner_id) != "shared":
        user_dir = f"data/pdfs/user_{owner_id}"
        if os.path.exists(user_dir):
            for f in sorted(os.listdir(user_dir)):
                if f.endswith(".pdf"):
                    paths_by_name[f] = os.path.join(user_dir, f)

    return list(paths_by_name.values())


def search_evidence(
    query: str,
    limit_per_doc: int = 5,
    item_type: str | None = None,
    allowed_docs: list[str] | None = None,
    owner_id: str | None = None,
):
    """Three-Stage Multimodal Hybrid RAG with per-user & per-document scope isolation."""
    if not client.collection_exists(collection_name):
        return []

    if allowed_docs is not None and len(allowed_docs) == 0:
        return []

    query_vector = embed_query(query)
    candidate_limit = max(limit_per_doc * 6, 30)

    active_docs = list_accessible_doc_paths(owner_id=owner_id)
    if allowed_docs is not None:
        allowed_set = {os.path.basename(d) for d in allowed_docs}
        active_docs = [p for p in active_docs if os.path.basename(p) in allowed_set]

    if not active_docs:
        return []

    fused_candidates = []

    for doc_path in active_docs:
        doc_filter = _build_filter(doc_path=doc_path, item_type=item_type, owner_id=owner_id)

        dense_pts = client.query_points(
            collection_name=collection_name,
            query=query_vector,
            limit=candidate_limit,
            with_payload=True,
            query_filter=doc_filter,
        ).points

        doc_records = []
        offset = None
        while True:
            batch, offset = client.scroll(
                collection_name=collection_name,
                scroll_filter=doc_filter,
                limit=500,
                offset=offset,
                with_payload=True,
                with_vectors=False,
            )
            doc_records.extend(batch)
            if offset is None:
                break
        lexical_pts = _bm25_rank_points(query, doc_records)[:candidate_limit]
        fused_candidates.extend(_rrf_fuse(dense_pts, lexical_pts)[:candidate_limit])

    if not fused_candidates:
        return []

    seen_texts = set()
    unique_points = []
    for point in fused_candidates:
        content = _get_content(point)
        if content and content not in seen_texts:
            seen_texts.add(content)
            unique_points.append(point)

    if not unique_points:
        return []

    pairs = [[query, _get_content(point)] for point in unique_points]
    scores = reranker.predict(pairs)

    min_score = -10.0 if item_type == "image" else -8.5
    scored_points = []
    for score, point in zip(scores, unique_points):
        f_score = float(score)
        if f_score > min_score:
            if getattr(point, "payload", None) is not None:
                point.payload["_rerank_score"] = round(f_score, 3)
            scored_points.append((f_score, point))

    if not scored_points:
        return []

    per_doc_cap = (
        4
        if len(active_docs) == 1
        else (3 if len(active_docs) == 2 else max(2, limit_per_doc // len(active_docs)))
    )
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

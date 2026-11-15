import os
import warnings
import concurrent.futures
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
    """Two-Stage RAG: Broad parallel Qdrant search -> Deduplication -> Cross-Encoder reranking."""
    query_vector = embed_query(query)
    candidate_limit = max(limit_per_doc * 3, 15)

    pdf_dir = "data/pdfs"
    active_docs = []
    if os.path.exists(pdf_dir):
        active_docs = [os.path.join(pdf_dir, f) for f in os.listdir(pdf_dir) if f.endswith(".pdf")]

    raw_points = []

    if not active_docs:
        response = client.query_points(
            collection_name=collection_name,
            query=query_vector,
            limit=candidate_limit,
            with_payload=True
        )
        raw_points = response.points
    else:
        def fetch_for_doc(doc_path):
            doc_filter = Filter(must=[FieldCondition(key="source_file", match=MatchValue(value=doc_path))])
            response = client.query_points(
                collection_name=collection_name,
                query=query_vector,
                limit=candidate_limit,
                with_payload=True,
                query_filter=doc_filter
            )
            return response.points

        with concurrent.futures.ThreadPoolExecutor() as executor:
            for res in executor.map(fetch_for_doc, active_docs):
                raw_points.extend(res)

    if not raw_points:
        return []

    # Deduplicate identical chunks before reranking
    seen_texts = set()
    unique_points = []
    for point in raw_points:
        content = point.payload.get("content", "").strip()
        if content and content not in seen_texts:
            seen_texts.add(content)
            unique_points.append(point)

    if not unique_points:
        return []

   # Stage 2: Logical Cross-Encoder Reranking against payload["content"]
    pairs = [[query, point.payload.get("content", "")] for point in unique_points]
    scores = reranker.predict(pairs)

    for score, point in zip(scores, unique_points):
        point.score = float(score)

    # Use a conservative floor (-9.5) since MS-MARCO raw logits vary by query length/phrasing
    relevant_points = [p for p in unique_points if p.score > -9.5]
    if not relevant_points:
        return []

    if not active_docs:
        relevant_points.sort(key=lambda x: x.score, reverse=True)
        return relevant_points[:limit_per_doc]

    per_doc_cap = 3 if len(active_docs) <= 2 else max(2, limit_per_doc // len(active_docs))
    balanced_points = []
    for doc_path in active_docs:
        doc_points = [p for p in relevant_points if p.payload.get("source_file") == doc_path]
        doc_points.sort(key=lambda x: x.score, reverse=True)
        balanced_points.extend(doc_points[:per_doc_cap])

    balanced_points.sort(key=lambda x: x.score, reverse=True)
    return balanced_points
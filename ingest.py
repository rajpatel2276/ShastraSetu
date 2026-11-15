import os
import re
import time
import uuid
import shutil
import pymupdf
from qdrant_client.models import Distance, VectorParams, PointStruct

# Share Qdrant client and ONNX CPU encoder from retrieve.py (0 GPU VRAM overhead)
from retrieve import client, collection_name, embed_query


def semantic_chunk_text(text: str, max_chars: int = 800) -> list[str]:
    """First-principles semantic chunking respecting sentence boundaries."""
    text = re.sub(r'(?<!\n)\n(?!\n)', ' ', text)
    sentences = re.split(r'(?<=[.!?])\s+', text)

    chunks = []
    current_chunk = ""

    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        if len(current_chunk) + len(sentence) + 1 <= max_chars:
            current_chunk += (" " + sentence) if current_chunk else sentence
        else:
            if current_chunk:
                chunks.append(current_chunk)
            current_chunk = sentence

    if current_chunk:
        chunks.append(current_chunk)

    return chunks


def manage_pdf_storage(upload_dir: str = "data/pdfs", max_files: int = 5):
    """Enforces a strict FIFO limit on stored PDFs to prevent system bloat."""
    os.makedirs(upload_dir, exist_ok=True)
    files = [os.path.join(upload_dir, f) for f in os.listdir(upload_dir) if f.endswith('.pdf')]

    if len(files) >= max_files:
        files.sort(key=os.path.getmtime)
        files_to_delete = files[:len(files) - max_files + 1]

        for old_file in files_to_delete:
            try:
                os.remove(old_file)
                print(f"🗑️ Storage Manager: Purged old PDF to prevent bloat -> {old_file}")
            except Exception as e:
                print(f"⚠️ Failed to delete old file {old_file}: {e}")


def ingest_pdf(pdf_path: str, original_filename: str = "document.pdf") -> int:
    print(f"Processing Uploaded PDF: {original_filename}")
    start_time = time.time()

    os.makedirs("data/pdfs", exist_ok=True)
    safe_filename = original_filename.replace(' ', '_')
    permanent_pdf_path = os.path.join("data/pdfs", safe_filename)

    if os.path.exists(permanent_pdf_path):
        print(f"⚠️ File '{original_filename}' already exists in the knowledge base. Skipping duplicate ingestion.")
        return 0

    shutil.copy(pdf_path, permanent_pdf_path)

    if not client.collection_exists(collection_name):
        client.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(size=512, distance=Distance.COSINE),
        )

    doc = pymupdf.open(permanent_pdf_path)
    points = []

    for page_num in range(len(doc)):
        page = doc[page_num]
        text = page.get_text()

        if text.strip():
            chunks = semantic_chunk_text(text, max_chars=800)
            for chunk in chunks:
                vector = embed_query(chunk)
                points.append(
                    PointStruct(
                        id=str(uuid.uuid4()),
                        vector=vector,
                        payload={
                            "type": "text",
                            "content": chunk,
                            "page": page_num + 1,
                            "source_file": permanent_pdf_path
                        }
                    )
                )

    if points:
        client.upsert(collection_name=collection_name, points=points)

    doc.close()

    end_time = time.time()
    print(f"✅ Multi-Doc Ingestion Complete: {len(points)} vectors embedded for {original_filename} in {end_time - start_time:.2f} seconds.")
    return len(points)
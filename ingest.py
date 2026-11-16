import io
import os
import re
import time
import uuid
import shutil
import pymupdf
from PIL import Image
from qdrant_client.models import Distance, VectorParams, PointStruct

# Share Qdrant client and ONNX CPU encoders from retrieve.py (0 GPU VRAM overhead)
from retrieve import client, collection_name, embed_query, embed_image, vision_ort_session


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


def _extract_and_embed_pdf(permanent_pdf_path: str, original_filename: str) -> list[PointStruct]:
    """Extracts semantic text chunks plus both raster and vector-drawn PDF figures."""
    doc = pymupdf.open(permanent_pdf_path)
    points = []
    seen_xrefs = set()
    safe_stem = os.path.splitext(os.path.basename(permanent_pdf_path))[0]

    if vision_ort_session is not None:
        os.makedirs("data/figures", exist_ok=True)

    for page_num in range(len(doc)):
        page = doc[page_num]
        text = page.get_text()

        # 1. Text Chunks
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

        # 2. Embedded Raster & Vector Figures (ONNX CPU Vision)
        if vision_ort_session is not None:
            page_snippet = re.sub(r'\s+', ' ', text).strip()[:400]
            page_figures_added = 0

            # 2A. Raster XObject bitmaps
            for img_idx, img_info in enumerate(page.get_images(full=True)):
                xref = img_info[0]
                if xref in seen_xrefs:
                    continue
                seen_xrefs.add(xref)

                try:
                    base_img = doc.extract_image(xref)
                    width, height = base_img.get("width", 0), base_img.get("height", 0)
                    if width < 150 or height < 150:
                        continue

                    pil_img = Image.open(io.BytesIO(base_img["image"])).convert("RGB")
                    fig_filename = f"{safe_stem}_p{page_num + 1}_fig{img_idx + 1}.png"
                    fig_path = os.path.join("data/figures", fig_filename)
                    pil_img.save(fig_path, format="PNG")

                    fig_vector = embed_image(pil_img)
                    points.append(
                        PointStruct(
                            id=str(uuid.uuid4()),
                            vector=fig_vector,
                            payload={
                                "type": "image",
                                "image_path": fig_path,
                                "content": f"[Figure on Page {page_num + 1} of {original_filename}] Context: {page_snippet}",
                                "page": page_num + 1,
                                "source_file": permanent_pdf_path
                            }
                        )
                    )
                    page_figures_added += 1
                except Exception as e:
                    print(f"⚠️ Skipping raster figure xref={xref} on page {page_num + 1}: {e}")

            # 2B. Vector-drawn Figures (standard in arXiv / LaTeX papers)
            fig_captions = re.findall(r'((?:Figure|Fig\.)\s*\d+[:.].{0,220})', re.sub(r'\s+', ' ', text))
            if page_figures_added == 0 and fig_captions:
                try:
                    caption_text = fig_captions[0].strip()
                    # Crop above the caption where the vector plot/diagram sits (or full page if caption is near top)
                    cap_rects = page.search_for(caption_text[:35])
                    clip_rect = page.rect
                    if cap_rects and cap_rects[0].y0 > 180:
                        clip_rect = pymupdf.Rect(36, 36, page.rect.width - 36, min(page.rect.height - 36, cap_rects[0].y1 + 20))

                    pix = page.get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5), clip=clip_rect)
                    pil_img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
                    fig_filename = f"{safe_stem}_p{page_num + 1}_vec1.png"
                    fig_path = os.path.join("data/figures", fig_filename)
                    pil_img.save(fig_path, format="PNG")

                    fig_vector = embed_image(pil_img)
                    points.append(
                        PointStruct(
                            id=str(uuid.uuid4()),
                            vector=fig_vector,
                            payload={
                                "type": "image",
                                "image_path": fig_path,
                                "content": f"[Figure on Page {page_num + 1} of {original_filename}] {caption_text}",
                                "page": page_num + 1,
                                "source_file": permanent_pdf_path
                            }
                        )
                    )
                except Exception as e:
                    print(f"⚠️ Skipping vector figure on page {page_num + 1}: {e}")

    doc.close()
    return points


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

    points = _extract_and_embed_pdf(permanent_pdf_path, original_filename)

    if points:
        client.upsert(collection_name=collection_name, points=points)

    end_time = time.time()
    print(f"✅ Multimodal Ingestion Complete: {len(points)} vectors embedded for {original_filename} in {end_time - start_time:.2f} seconds.")
    return len(points)
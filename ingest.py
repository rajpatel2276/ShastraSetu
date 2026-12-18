import io
import os
import re
import time
import uuid
import shutil
import pymupdf
from PIL import Image
from qdrant_client.models import Distance, VectorParams, PointStruct

from retrieve import client, collection_name, embed_query, embed_image, vision_ort_session


def semantic_chunk_text(text: str, max_chars: int = 800, overlap_chars: int = 120) -> list[str]:
    """Sentence-aware semantic chunking with trailing overlap to preserve cross-boundary facts."""
    text = re.sub(r'(?<!\n)\n(?!\n)', ' ', text)
    sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', text) if s.strip()]

    chunks = []
    current_sentences: list[str] = []
    current_len = 0

    for sentence in sentences:
        add_len = len(sentence) + (1 if current_sentences else 0)
        if current_len + add_len <= max_chars:
            current_sentences.append(sentence)
            current_len += add_len
        else:
            if current_sentences:
                chunks.append(" ".join(current_sentences))
                # Carry trailing sentences up to overlap_chars into the next chunk
                overlap: list[str] = []
                overlap_len = 0
                for prev_s in reversed(current_sentences):
                    if overlap_len + len(prev_s) <= overlap_chars or not overlap:
                        overlap.insert(0, prev_s)
                        overlap_len += len(prev_s) + 1
                    else:
                        break
                current_sentences = overlap + [sentence]
                current_len = sum(len(s) for s in current_sentences) + len(current_sentences) - 1
            else:
                current_sentences = [sentence]
                current_len = len(sentence)

    if current_sentences:
        chunks.append(" ".join(current_sentences))

    return chunks


def _extract_and_embed_pdf(
    permanent_pdf_path: str,
    original_filename: str,
    owner_id: str = "shared",
) -> list[PointStruct]:
    """Extracts semantic text chunks plus raster and vector-drawn PDF figures tagged with owner_id."""
    doc = pymupdf.open(permanent_pdf_path)
    points = []
    seen_xrefs = set()
    owner_tag = str(owner_id)
    safe_stem = f"u{owner_tag}_{os.path.splitext(os.path.basename(permanent_pdf_path))[0]}"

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
                            "source_file": permanent_pdf_path,
                            "owner_id": owner_tag,
                        },
                    )
                )

        # 2. Embedded Raster & Vector Figures (ONNX CPU Vision)
        if vision_ort_session is not None:
            page_snippet = re.sub(r'\s+', ' ', text).strip()[:400]
            page_figures_added = 0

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
                                "source_file": permanent_pdf_path,
                                "owner_id": owner_tag,
                            },
                        )
                    )
                    page_figures_added += 1
                except Exception as e:
                    print(f"⚠️ Skipping raster figure xref={xref} on page {page_num + 1}: {e}")

            fig_captions = re.findall(r'((?:Figure|Fig\.)\s*\d+[:.].{0,220})', re.sub(r'\s+', ' ', text))
            if page_figures_added == 0 and fig_captions:
                try:
                    caption_text = fig_captions[0].strip()
                    cap_rects = page.search_for(caption_text[:35])
                    clip_rect = page.rect
                    if cap_rects and cap_rects[0].y0 > 180:
                        clip_rect = pymupdf.Rect(
                            36,
                            36,
                            page.rect.width - 36,
                            min(page.rect.height - 36, cap_rects[0].y1 + 20),
                        )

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
                                "source_file": permanent_pdf_path,
                                "owner_id": owner_tag,
                            },
                        )
                    )
                except Exception as e:
                    print(f"⚠️ Skipping vector figure on page {page_num + 1}: {e}")

    doc.close()
    return points


def ingest_pdf(
    pdf_path: str,
    original_filename: str = "document.pdf",
    owner_id: str = "shared",
) -> int:
    owner_tag = str(owner_id)
    target_dir = "data/pdfs/shared" if owner_tag == "shared" else f"data/pdfs/user_{owner_tag}"
    os.makedirs(target_dir, exist_ok=True)

    safe_filename = os.path.basename(original_filename).replace(" ", "_")
    permanent_pdf_path = os.path.join(target_dir, safe_filename)

    print(f"Processing PDF [{owner_tag}]: {original_filename} -> {permanent_pdf_path}")
    start_time = time.time()

    if os.path.abspath(pdf_path) != os.path.abspath(permanent_pdf_path):
        if os.path.exists(permanent_pdf_path):
            print(f"⚠️ File '{original_filename}' already exists for owner '{owner_tag}'. Skipping duplicate.")
            return 0
        shutil.copy(pdf_path, permanent_pdf_path)

    if not client.collection_exists(collection_name):
        client.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(size=512, distance=Distance.COSINE),
        )

    points = _extract_and_embed_pdf(permanent_pdf_path, original_filename, owner_id=owner_tag)

    if points:
        client.upsert(collection_name=collection_name, points=points)

    end_time = time.time()
    print(
        f"✅ Multimodal Ingestion Complete [{owner_tag}]: {len(points)} vectors embedded "
        f"for {original_filename} in {end_time - start_time:.2f} seconds."
    )
    return len(points)

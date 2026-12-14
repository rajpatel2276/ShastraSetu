FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/app/.cache/huggingface \
    OMP_NUM_THREADS=2

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    libglib2.0-0 \
    libgl1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch && \
    pip install --no-cache-dir onnx onnxscript onnxruntime sentence-transformers

COPY requirements.txt .
RUN grep -vE '^(torch|torchvision|torchaudio|nvidia-)' requirements.txt > requirements-nocuda.txt && \
    pip install --no-cache-dir -r requirements-nocuda.txt && \
    rm -f requirements-nocuda.txt

# Export ONNX models & cache CrossEncoder BEFORE copying frequently edited app/UI files
COPY export_onnx.py export_vision_onnx.py ./
RUN python export_onnx.py && \
    python export_vision_onnx.py && \
    python -c "from sentence_transformers import CrossEncoder; CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2', max_length=512, device='cpu')" && \
    mkdir -p data/pdfs data/figures data/images qdrant_data

# Copy application code & built Vite UI last so edits rebuild instantaneously
COPY retrieve.py ingest.py agent.py main.py index.html verify_all.py ./
COPY frontend/dist ./frontend/dist

EXPOSE 8000

CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/app/.cache/huggingface \
    OMP_NUM_THREADS=2

WORKDIR /app

# System libraries required by PyMuPDF and ONNX Runtime CPU
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    libglib2.0-0 \
    libgl1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install CPU-only PyTorch and explicit ONNX/Cross-Encoder runtime packages
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch && \
    pip install --no-cache-dir onnx onnxscript onnxruntime sentence-transformers

# Install remaining requirements without pulling CUDA wheels
COPY requirements.txt .
RUN grep -vE '^(torch|torchvision|torchaudio|nvidia-)' requirements.txt > requirements-nocuda.txt && \
    pip install --no-cache-dir -r requirements-nocuda.txt && \
    rm -f requirements-nocuda.txt

# Copy production application source only
COPY export_onnx.py export_vision_onnx.py retrieve.py ingest.py agent.py main.py index.html verify_all.py ./

# Bake ONNX CPU encoders and Cross-Encoder weights into image layers
RUN python export_onnx.py && \
    python export_vision_onnx.py && \
    python -c "from sentence_transformers import CrossEncoder; CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2', max_length=512, device='cpu')" && \
    mkdir -p data/pdfs data/figures data/images qdrant_data

EXPOSE 8000

CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]
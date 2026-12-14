import os
import re
import hmac
import json
import time
import base64
import shutil
import asyncio
import hashlib
import logging
import secrets
import sqlite3
import mimetypes
import requests
from typing import Optional
from collections import defaultdict
from dotenv import load_dotenv
from pydantic import BaseModel
from fastapi import FastAPI, HTTPException, UploadFile, File, BackgroundTasks, Header, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from qdrant_client import models

from agent import app as debate_graph, generate_highlighted_citation
from ingest import ingest_pdf
from retrieve import client, collection_name

load_dotenv()
app = FastAPI(title="ShastraSetu Engine")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs("data/images", exist_ok=True)
os.makedirs("data/figures", exist_ok=True)
os.makedirs("data/pdfs", exist_ok=True)
app.mount("/data", StaticFiles(directory="data"), name="data")

FRONTEND_DIST = os.path.join("frontend", "dist")
if os.path.exists(os.path.join(FRONTEND_DIST, "assets")):
    app.mount("/assets", StaticFiles(directory=os.path.join(FRONTEND_DIST, "assets")), name="assets")

# Tracks background PDF ingestion jobs so large treatises never hit Cloudflare's 100s timeout
INGESTION_TASKS: dict[str, dict] = {}

# Persistent SQLite user database (stored inside mounted data/ volume)
USERS_DB_PATH = os.path.join("data", "users.db")
TOKEN_SECRET = os.getenv("JWT_SECRET", "shastrasetu-local-signing-key-2026").encode("utf-8")

# Simple sliding-window rate limiter (max 25 evaluations per minute per client IP)
RATE_LIMIT_WINDOW = 60
RATE_LIMIT_MAX = 25
_REQUEST_LOG: dict[str, list[float]] = defaultdict(list)


def _init_users_db() -> None:
    with sqlite3.connect(USERS_DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                role TEXT NOT NULL DEFAULT 'Researcher',
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                created_at REAL NOT NULL
            )
            """
        )
        conn.commit()


_init_users_db()


def _hash_password(password: str, salt: str) -> str:
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return dk.hex()


def _create_session_token(user_id: int, email: str) -> str:
    payload = json.dumps({"uid": user_id, "email": email, "exp": int(time.time()) + 86400 * 7})
    b64_payload = base64.urlsafe_b64encode(payload.encode("utf-8")).decode("utf-8")
    sig = hmac.new(TOKEN_SECRET, b64_payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{b64_payload}.{sig}"


def _decode_session_token(token: Optional[str]) -> Optional[dict]:
    if not token or "." not in token:
        return None
    try:
        b64_payload, sig = token.split(".", 1)
        expected_sig = hmac.new(TOKEN_SECRET, b64_payload.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return None
        data = json.loads(base64.urlsafe_b64decode(b64_payload.encode("utf-8")).decode("utf-8"))
        if data.get("exp", 0) < time.time():
            return None
        return data
    except Exception:
        return None


def _get_current_user(authorization: Optional[str]) -> Optional[dict]:
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization[7:].strip()
    claims = _decode_session_token(token)
    if not claims:
        return None
    with sqlite3.connect(USERS_DB_PATH) as conn:
        row = conn.execute(
            "SELECT id, full_name, email, role FROM users WHERE id = ?",
            (claims["uid"],)
        ).fetchone()
        if not row:
            return None
        return {"id": row[0], "full_name": row[1], "email": row[2], "role": row[3]}


def _check_rate_limit(client_ip: str) -> None:
    now = time.time()
    recent = [ts for ts in _REQUEST_LOG[client_ip] if now - ts < RATE_LIMIT_WINDOW]
    if len(recent) >= RATE_LIMIT_MAX:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded ({RATE_LIMIT_MAX} claims/min). Please wait a few seconds."
        )
    recent.append(now)
    _REQUEST_LOG[client_ip] = recent


class SignupRequest(BaseModel):
    full_name: str
    email: str
    password: str
    role: str = "Researcher"


class LoginRequest(BaseModel):
    email: str
    password: str


class ArtifactRequest(BaseModel):
    full_text: str
    metadata: list


class ClaimRequest(BaseModel):
    claim: str
    allow_web_search: bool = False
    history: list[dict] = []
    allowed_docs: Optional[list[str]] = None


def _build_gemini_parts(prompt: str, image_paths: list[str]) -> list[dict]:
    parts = [{"text": prompt}]
    for img_path in image_paths:
        if img_path and os.path.exists(img_path):
            mime_type, _ = mimetypes.guess_type(img_path)
            with open(img_path, "rb") as f:
                b64_data = base64.b64encode(f.read()).decode("utf-8")
            parts.append({
                "inlineData": {
                    "mimeType": mime_type or "image/png",
                    "data": b64_data
                }
            })
    return parts


# --- Authentication Endpoints ---
@app.post("/auth/signup")
async def signup(payload: SignupRequest):
    name = payload.full_name.strip()
    email = payload.email.strip().lower()
    role = payload.role.strip() or "Researcher"

    if len(name) < 2:
        raise HTTPException(status_code=400, detail="Please enter your full name.")
    if "@" not in email or "." not in email:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if len(payload.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters.")

    salt = secrets.token_hex(16)
    pwd_hash = _hash_password(payload.password, salt)

    try:
        with sqlite3.connect(USERS_DB_PATH) as conn:
            cur = conn.execute(
                "INSERT INTO users (full_name, email, role, password_hash, salt, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (name, email, role, pwd_hash, salt, time.time())
            )
            conn.commit()
            user_id = cur.lastrowid
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    token = _create_session_token(user_id, email)
    return {
        "token": token,
        "user": {"id": user_id, "full_name": name, "email": email, "role": role}
    }


@app.post("/auth/login")
async def login(payload: LoginRequest):
    email = payload.email.strip().lower()
    with sqlite3.connect(USERS_DB_PATH) as conn:
        row = conn.execute(
            "SELECT id, full_name, email, role, password_hash, salt FROM users WHERE email = ?",
            (email,)
        ).fetchone()

    if not row:
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    user_id, full_name, db_email, role, stored_hash, salt = row
    computed_hash = _hash_password(payload.password, salt)
    if not hmac.compare_digest(computed_hash, stored_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    token = _create_session_token(user_id, db_email)
    return {
        "token": token,
        "user": {"id": user_id, "full_name": full_name, "email": db_email, "role": role}
    }


@app.get("/auth/me")
async def auth_me(authorization: Optional[str] = Header(default=None)):
    user = _get_current_user(authorization)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated.")
    return {"user": user}


# --- Core Debate RAG Endpoints ---
@app.post("/evaluate_claim")
async def evaluate_claim(request: ClaimRequest, raw_request: Request):
    client_ip = raw_request.client.host if raw_request.client else "unknown"
    _check_rate_limit(client_ip)

    server_start = time.time()
    print("\n=== 🔍 BACKEND PROFILING STARTED ===")
    print(
        f"⏳ [PROFILE] Executing LangGraph | History turns: {len(request.history)} "
        f"| Scope: {request.allowed_docs if request.allowed_docs is not None else 'ALL'}..."
    )

    initial_state = {
        "claim": request.claim,
        "allow_web_search": request.allow_web_search,
        "history": request.history,
        "allowed_docs": request.allowed_docs,
        "text_context": [],
        "web_context": [],
        "retrieved_metadata": [],
        "image_context": [],
        "retrieval_stats": {},
        "needs_web_search": False,
        "final_prompt": "",
        "final_response": ""
    }
    output_state = await asyncio.to_thread(debate_graph.invoke, initial_state)

    langgraph_duration = time.time() - server_start
    print(f"✅ [PROFILE] LangGraph finished in {langgraph_duration:.2f} seconds.")

    metadata = output_state.get("retrieved_metadata", [])
    prompt = output_state["final_prompt"]
    retrieved_figures = output_state.get("image_context", [])
    retrieval_stats = output_state.get("retrieval_stats", {})

    def event_generator():
        try:
            print("⏳ [PROFILE] Initializing Gemini REST API stream...")
            api_key = os.getenv("GOOGLE_API_KEY")

            if not api_key:
                yield f"data: {json.dumps({'type': 'error', 'content': 'Critical Error: GOOGLE_API_KEY is missing.'})}\n\n"
                return

            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:streamGenerateContent?alt=sse&key={api_key}"
            parts = _build_gemini_parts(prompt, retrieved_figures)
            payload = {
                "contents": [{"parts": parts}],
                "generationConfig": {
                    "temperature": 0.0
                }
            }

            ttft_val = None
            full_text = ""

            with requests.post(url, headers={"Content-Type": "application/json"}, json=payload, stream=True, timeout=(10, 60)) as res:
                if res.status_code != 200:
                    error_msg = f"Google API Error {res.status_code}: {res.text}"
                    print(f"❌ [PROFILE] {error_msg}")
                    yield f"data: {json.dumps({'type': 'error', 'content': error_msg})}\n\n"
                    return

                for line in res.iter_lines():
                    if line:
                        decoded = line.decode('utf-8')
                        if decoded.startswith("data: "):
                            data_str = decoded[6:]
                            if data_str.strip() == "" or data_str == "[DONE]":
                                continue

                            try:
                                chunk_data = json.loads(data_str)
                                candidates = chunk_data.get("candidates", [])
                                if candidates:
                                    res_parts = candidates[0].get("content", {}).get("parts", [])
                                    if res_parts:
                                        text_chunk = res_parts[0].get("text", "")

                                        if ttft_val is None:
                                            ttft_val = round(time.time() - server_start, 2)
                                            print(f"✅ [PROFILE] Gemini REST TTFT: {ttft_val:.2f} seconds.")

                                        full_text += text_chunk
                                        yield f"data: {json.dumps({'type': 'chunk', 'content': text_chunk})}\n\n"
                            except Exception:
                                pass

                total_elapsed = round(time.time() - server_start, 2)
                print(f"✅ [PROFILE] Total Stream Complete in {total_elapsed:.2f} seconds.\n")
                telemetry = {
                    **retrieval_stats,
                    "ttft_s": ttft_val or total_elapsed,
                    "total_s": total_elapsed
                }
                yield f"data: {json.dumps({'type': 'complete', 'metadata': metadata, 'full_text': full_text, 'telemetry': telemetry})}\n\n"

        except requests.exceptions.ConnectTimeout:
            error_msg = "Connect Timeout: Could not establish connection to Google servers within 10s."
            yield f"data: {json.dumps({'type': 'error', 'content': error_msg})}\n\n"
        except requests.exceptions.ReadTimeout:
            error_msg = "Read Timeout: Google's API took >60s to process this multi-document context."
            yield f"data: {json.dumps({'type': 'error', 'content': error_msg})}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'content': f'LLM Stream Error: {str(e)}'})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


def prune_old_artifacts(image_dir: str = "data/images", max_files: int = 20):
    if not os.path.exists(image_dir):
        return
    files = [
        os.path.join(image_dir, f)
        for f in os.listdir(image_dir)
        if f.startswith("citation_") and f.endswith(".png")
    ]
    if len(files) > max_files:
        files.sort(key=os.path.getmtime)
        for old_file in files[:-max_files]:
            try:
                os.remove(old_file)
            except OSError:
                pass


@app.post("/generate_artifact")
async def generate_artifact(request: ArtifactRequest):
    if not request.metadata:
        return {"status": "success", "image_context": [], "artifacts": []}

    cited_pairs = re.findall(
        r'\[([^\],\n]+\.pdf),\s*Page\s*(\d+)\]\s*:?\s*"([^"]*)"',
        request.full_text,
        re.IGNORECASE
    )

    images = []
    artifacts = []
    rendered_pages = set()

    for idx, (cited_doc, cited_page, target_quote) in enumerate(cited_pairs):
        cited_doc = cited_doc.strip()
        cited_page = str(cited_page).strip()

        best_match = None
        for meta in request.metadata:
            if meta.get("doc_name") == cited_doc and str(meta.get("page")).strip() == cited_page:
                best_match = meta
                break

        if not best_match:
            norm_quote = re.sub(r'\s+', ' ', target_quote.replace('- ', '')).strip()[:25]
            for meta in request.metadata:
                norm_chunk = re.sub(r'\s+', ' ', meta.get("chunk", "").replace('- ', ''))
                if norm_quote and norm_quote in norm_chunk:
                    best_match = meta
                    break

        if best_match:
            page_key = (best_match["source"], str(best_match["page"]))
            if page_key in rendered_pages:
                continue
            rendered_pages.add(page_key)

            img_path = generate_highlighted_citation(
                text_chunk=target_quote,
                page_num=best_match["page"],
                output_filename=f"citation_{idx}_{int(time.time())}.png",
                source_pdf=best_match["source"]
            )
            if img_path:
                images.append(img_path)
                artifacts.append({
                    "url": img_path,
                    "doc_name": best_match.get("doc_name", cited_doc),
                    "page": str(best_match["page"])
                })

    prune_old_artifacts(max_files=20)
    return {"status": "success", "image_context": images, "artifacts": artifacts}


@app.get("/documents")
async def list_documents():
    pdf_dir = "data/pdfs"
    if not os.path.exists(pdf_dir):
        return {"documents": []}

    files = [f for f in os.listdir(pdf_dir) if f.endswith('.pdf')]
    return {"documents": files}


def _run_background_ingestion(temp_path: str, original_filename: str, safe_filename: str):
    try:
        vectors_created = ingest_pdf(temp_path, original_filename=original_filename)
        INGESTION_TASKS[safe_filename] = {
            "status": "complete",
            "filename": original_filename,
            "vectors": vectors_created
        }
    except Exception as e:
        logging.error(f"Background Ingestion Error ({original_filename}): {str(e)}")
        INGESTION_TASKS[safe_filename] = {
            "status": "error",
            "filename": original_filename,
            "error": str(e)
        }
    finally:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass


@app.post("/upload_pdf")
async def upload_pdf(background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    safe_filename = os.path.basename(file.filename).replace(' ', '_')
    temp_path = f"temp_{int(time.time())}_{safe_filename}"

    try:
        with open(temp_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        INGESTION_TASKS[safe_filename] = {
            "status": "processing",
            "filename": file.filename,
            "vectors": 0
        }
        background_tasks.add_task(_run_background_ingestion, temp_path, file.filename, safe_filename)
        return {
            "status": "processing",
            "filename": file.filename,
            "safe_filename": safe_filename,
            "message": "PDF uploaded. Background ONNX embedding started."
        }
    except Exception as e:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        logging.error(f"Upload Save Error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/ingestion_status")
async def ingestion_status():
    return {"tasks": INGESTION_TASKS}


@app.delete("/documents/{filename}")
async def delete_document(filename: str):
    safe_name = os.path.basename(filename)
    file_path = os.path.join("data/pdfs", safe_name)

    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found.")

    try:
        os.remove(file_path)
        client.delete(
            collection_name=collection_name,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="source_file",
                            match=models.MatchValue(value=file_path)
                        )
                    ]
                )
            )
        )

        stem = os.path.splitext(safe_name)[0]
        if os.path.exists("data/figures"):
            for fig_file in os.listdir("data/figures"):
                if fig_file.startswith(f"{stem}_p") and fig_file.endswith(".png"):
                    try:
                        os.remove(os.path.join("data/figures", fig_file))
                    except OSError:
                        pass

        INGESTION_TASKS.pop(safe_name, None)
        print(f"🗑️ Successfully deleted {safe_name} and purged its vectors & figures.")
        return {"status": "success", "message": f"Deleted {safe_name}"}
    except Exception as e:
        print(f"⚠️ Delete Error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


# --- SPA Catch-All Serving Built Vite React UI (with fallback to index.html) ---
@app.get("/{full_path:path}", response_class=HTMLResponse)
async def serve_spa(full_path: str):
    dist_index = os.path.join(FRONTEND_DIST, "index.html")
    if os.path.exists(dist_index):
        return FileResponse(dist_index)
    with open("index.html", "r") as f:
        return f.read()
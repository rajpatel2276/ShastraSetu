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
import smtplib
import sqlite3
import mimetypes
from email.message import EmailMessage
from typing import Optional
from collections import defaultdict
from dotenv import load_dotenv
from pydantic import BaseModel
from fastapi import FastAPI, HTTPException, UploadFile, File, BackgroundTasks, Header, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from qdrant_client import models
import requests

from agent import app as debate_graph, generate_highlighted_citation
from ingest import ingest_pdf
from retrieve import client, collection_name, list_accessible_doc_paths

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
os.makedirs("data/pdfs/shared", exist_ok=True)
if not client.collection_exists(collection_name) and os.path.exists("data/pdfs/shared"):
    for _shared_pdf in sorted(os.listdir("data/pdfs/shared")):
        if _shared_pdf.endswith(".pdf"):
            ingest_pdf(os.path.join("data/pdfs/shared", _shared_pdf), original_filename=_shared_pdf, owner_id="shared")
app.mount("/data", StaticFiles(directory="data"), name="data")

FRONTEND_DIST = os.path.join("frontend", "dist")
if os.path.exists(os.path.join(FRONTEND_DIST, "assets")):
    app.mount("/assets", StaticFiles(directory=os.path.join(FRONTEND_DIST, "assets")), name="assets")

# Tracks background PDF ingestion jobs
INGESTION_TASKS: dict[str, dict] = {}

# Persistent SQLite user database (stored inside mounted data/ volume)
USERS_DB_PATH = os.path.join("data", "users.db")
TOKEN_SECRET = os.getenv("JWT_SECRET", "shastrasetu-local-signing-key-2026").encode("utf-8")
OTP_TTL_SECONDS = 15 * 60  # 15 minutes

# Sliding-window rate limiter (max 25 evaluations per minute per client IP)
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
                is_verified INTEGER NOT NULL DEFAULT 0,
                otp_code TEXT,
                otp_expires_at REAL,
                token_version INTEGER NOT NULL DEFAULT 1,
                created_at REAL NOT NULL
            )
            """
        )
        # Migrate older users.db tables safely if columns are missing
        existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "is_verified" not in existing_cols:
            conn.execute("ALTER TABLE users ADD COLUMN is_verified INTEGER NOT NULL DEFAULT 1")
        if "otp_code" not in existing_cols:
            conn.execute("ALTER TABLE users ADD COLUMN otp_code TEXT")
        if "otp_expires_at" not in existing_cols:
            conn.execute("ALTER TABLE users ADD COLUMN otp_expires_at REAL")
        if "token_version" not in existing_cols:
            conn.execute("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 1")
        conn.commit()


_init_users_db()


def _validate_password_strength(password: str) -> None:
    if len(password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters long.")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise HTTPException(status_code=400, detail="Password must include at least one letter and one number.")


def _hash_password(password: str, salt: str) -> str:
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return dk.hex()


def _generate_otp() -> str:
    return f"{secrets.randbelow(900000) + 100000}"


def _send_otp_email(to_email: str, full_name: str, otp_code: str, purpose: str = "Email Verification") -> bool:
    """Sends an authentic HTML + plain-text ShastraSetu OTP email when SMTP_* is configured."""
    smtp_host = os.getenv("SMTP_HOST", "").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_pass = os.getenv("SMTP_PASS", "").strip()
    smtp_from = os.getenv("SMTP_FROM", f"ShastraSetu Desk <{smtp_user}>" if smtp_user else "noreply@shastrasetu.local").strip()

    print(f"🔐 [AUTH OTP] {purpose} code for {to_email}: {otp_code} (expires in 15 min)")

    if not smtp_host or not smtp_user or not smtp_pass:
        return False

    plain_body = (
        f"Namaste {full_name},\n\n"
        f"Your ShastraSetu {purpose.lower()} code is: {otp_code}\n\n"
        f"This code remains valid for 15 minutes. If you did not initiate this request, you may safely ignore this message.\n\n"
        f"— ShastraSetu Cross-Treatise Verification Engine"
    )

    html_body = f"""\
    <!DOCTYPE html>
    <html>
    <body style="margin:0;padding:24px;background-color:#21160F;font-family:Georgia,'Times New Roman',serif;color:#23150B;">
      <table width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;margin:0 auto;background-color:#FAF4E6;border:2px solid #B57E1D;border-radius:8px;overflow:hidden;">
        <tr>
          <td style="background-color:#3B2415;padding:18px 24px;border-bottom:2px solid #B57E1D;">
            <div style="font-size:18px;font-weight:bold;letter-spacing:2px;color:#F4D483;">SHASTRASETU</div>
            <div style="font-family:monospace;font-size:11px;letter-spacing:1.5px;color:#D6BE96;margin-top:2px;">
              CROSS-TREATISE VERIFICATION LEDGER
            </div>
          </td>
        </tr>
        <tr>
          <td style="padding:26px 24px;">
            <p style="margin:0 0 14px 0;font-size:15px;">Namaste <strong>{full_name}</strong>,</p>
            <p style="margin:0 0 18px 0;font-size:14px;line-height:1.6;color:#4A3523;">
              Use the one-time seal below to complete your <strong>{purpose}</strong> on the ShastraSetu Study Desk:
            </p>
            <div style="background-color:#E8DEC8;border:1px solid #A48F6B;border-radius:6px;padding:16px;text-align:center;margin:20px 0;">
              <span style="font-family:'Courier New',monospace;font-size:28px;font-weight:bold;letter-spacing:8px;color:#7A1616;">
                {otp_code}
              </span>
            </div>
            <p style="margin:0;font-size:12px;line-height:1.5;color:#6B4E31;">
              This code expires in <strong>15 minutes</strong>. Never share this code with anyone.
              If you did not request this, no action is required.
            </p>
          </td>
        </tr>
        <tr>
          <td style="background-color:#EFE3C8;padding:12px 24px;border-top:1px solid #C6B18B;font-family:monospace;font-size:11px;color:#6B4E31;">
            ShastraSetu • Kautilya Arthashastra & Nyaya Sutras Dialectic Engine
          </td>
        </tr>
      </table>
    </body>
    </html>
    """

    try:
        from email.utils import formatdate, make_msgid
        msg = EmailMessage()
        if "reset" in purpose.lower():
            msg["Subject"] = "Reset your ShastraSetu password"
        else:
            msg["Subject"] = f"Your ShastraSetu verification code: {otp_code}"
        msg["From"] = smtp_from if "<" in smtp_from else f"ShastraSetu <{smtp_user}>"
        msg["To"] = to_email
        msg["Reply-To"] = smtp_user
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = make_msgid(domain="shastrasetu.local")
        msg.set_content(plain_body)
        msg.add_alternative(html_body, subtype="html")

        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
        return True
    except Exception as exc:
        logging.warning(f"SMTP delivery failed for {to_email}: {exc}")
        return False


def _create_session_token(user_id: int, email: str, token_version: int = 1) -> str:
    payload = json.dumps(
        {"uid": user_id, "email": email, "ver": token_version, "exp": int(time.time()) + 86400 * 7},
        separators=(",", ":"),
    )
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
            "SELECT id, full_name, email, role, is_verified, token_version FROM users WHERE id = ?",
            (claims["uid"],),
        ).fetchone()
        if not row:
            return None
        if not row[4]:
            return None
        if claims.get("ver", 1) != row[5]:
            return None
        return {"id": row[0], "full_name": row[1], "email": row[2], "role": row[3]}


def require_auth(authorization: Optional[str] = Header(default=None)) -> dict:
    user = _get_current_user(authorization)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required. Please sign in.")
    return user


def _check_rate_limit(client_ip: str) -> None:
    now = time.time()
    recent = [ts for ts in _REQUEST_LOG[client_ip] if now - ts < RATE_LIMIT_WINDOW]
    if len(recent) >= RATE_LIMIT_MAX:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded ({RATE_LIMIT_MAX} claims/min). Please wait a few seconds.",
        )
    recent.append(now)
    _REQUEST_LOG[client_ip] = recent


class SignupRequest(BaseModel):
    full_name: str
    email: str
    password: str
    role: str = "Researcher"


class VerifyEmailRequest(BaseModel):
    email: str
    otp_code: str


class ResendOtpRequest(BaseModel):
    email: str


class LoginRequest(BaseModel):
    email: str
    password: str


class ForgotPasswordRequest(BaseModel):
    email: str


class ResetPasswordRequest(BaseModel):
    email: str
    otp_code: str
    new_password: str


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
                    "data": b64_data,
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
        raise HTTPException(status_code=400, detail="Please enter your full name (at least 2 characters).")
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    _validate_password_strength(payload.password)

    salt = secrets.token_hex(16)
    pwd_hash = _hash_password(payload.password, salt)
    otp_code = _generate_otp()
    otp_expires = time.time() + OTP_TTL_SECONDS

    with sqlite3.connect(USERS_DB_PATH) as conn:
        existing = conn.execute(
            "SELECT id, is_verified FROM users WHERE email = ?", (email,)
        ).fetchone()
        if existing and existing[1] == 1:
            raise HTTPException(status_code=409, detail="An account with this email already exists. Please sign in.")
        if existing and existing[1] == 0:
            # Update unverified pending registration with fresh OTP
            conn.execute(
                """
                UPDATE users
                SET full_name = ?, role = ?, password_hash = ?, salt = ?, otp_code = ?, otp_expires_at = ?
                WHERE id = ?
                """,
                (name, role, pwd_hash, salt, otp_code, otp_expires, existing[0]),
            )
        else:
            conn.execute(
                """
                INSERT INTO users (full_name, email, role, password_hash, salt, is_verified, otp_code, otp_expires_at, created_at)
                VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?)
                """,
                (name, email, role, pwd_hash, salt, otp_code, otp_expires, time.time()),
            )
        conn.commit()

    email_sent = _send_otp_email(email, name, otp_code, purpose="Email Verification")
    resp = {
        "requires_verification": True,
        "email": email,
        "email_sent": email_sent,
        "message": (
            f"Verification code sent to {email}."
            if email_sent
            else f"Verification code generated for {email} (SMTP not configured; check server logs or use code below)."
        ),
    }
    if not email_sent:
        resp["dev_otp"] = otp_code
    return resp


@app.post("/auth/verify_email")
async def verify_email(payload: VerifyEmailRequest):
    email = payload.email.strip().lower()
    code = payload.otp_code.strip()

    with sqlite3.connect(USERS_DB_PATH) as conn:
        row = conn.execute(
            "SELECT id, full_name, email, role, is_verified, otp_code, otp_expires_at, token_version FROM users WHERE email = ?",
            (email,),
        ).fetchone()

        if not row:
            raise HTTPException(status_code=404, detail="No registration found for this email.")

        user_id, full_name, db_email, role, is_verified, stored_otp, expires_at, token_version = row

        if is_verified == 1:
            token = _create_session_token(user_id, db_email, token_version)
            return {
                "token": token,
                "user": {"id": user_id, "full_name": full_name, "email": db_email, "role": role},
            }

        if not stored_otp or not hmac.compare_digest(code, stored_otp):
            raise HTTPException(status_code=400, detail="Invalid verification code.")

        if (expires_at or 0) < time.time():
            raise HTTPException(status_code=400, detail="Verification code expired. Please request a new code.")

        conn.execute(
            "UPDATE users SET is_verified = 1, otp_code = NULL, otp_expires_at = NULL WHERE id = ?",
            (user_id,),
        )
        conn.commit()

    token = _create_session_token(user_id, db_email, token_version)
    return {
        "token": token,
        "user": {"id": user_id, "full_name": full_name, "email": db_email, "role": role},
    }


@app.post("/auth/resend_otp")
async def resend_otp(payload: ResendOtpRequest):
    email = payload.email.strip().lower()
    with sqlite3.connect(USERS_DB_PATH) as conn:
        row = conn.execute(
            "SELECT id, full_name, is_verified FROM users WHERE email = ?",
            (email,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="No account found for this email.")
        if row[2] == 1:
            raise HTTPException(status_code=400, detail="This email is already verified. Please sign in.")

        otp_code = _generate_otp()
        conn.execute(
            "UPDATE users SET otp_code = ?, otp_expires_at = ? WHERE id = ?",
            (otp_code, time.time() + OTP_TTL_SECONDS, row[0]),
        )
        conn.commit()

    email_sent = _send_otp_email(email, row[1], otp_code, purpose="Email Verification")
    resp = {"email_sent": email_sent, "message": "A new 6-digit verification code has been issued."}
    if not email_sent:
        resp["dev_otp"] = otp_code
    return resp


@app.post("/auth/login")
async def login(payload: LoginRequest):
    email = payload.email.strip().lower()
    with sqlite3.connect(USERS_DB_PATH) as conn:
        row = conn.execute(
            "SELECT id, full_name, email, role, password_hash, salt, is_verified, token_version FROM users WHERE email = ?",
            (email,),
        ).fetchone()

    if not row:
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    user_id, full_name, db_email, role, stored_hash, salt, is_verified, token_version = row
    computed_hash = _hash_password(payload.password, salt)
    if not hmac.compare_digest(computed_hash, stored_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    if not is_verified:
        raise HTTPException(
            status_code=403,
            detail="Email not verified yet. Please complete OTP verification first.",
        )

    token = _create_session_token(user_id, db_email, token_version)
    return {
        "token": token,
        "user": {"id": user_id, "full_name": full_name, "email": db_email, "role": role},
    }


@app.post("/auth/forgot_password")
async def forgot_password(payload: ForgotPasswordRequest):
    email = payload.email.strip().lower()
    with sqlite3.connect(USERS_DB_PATH) as conn:
        row = conn.execute("SELECT id, full_name FROM users WHERE email = ?", (email,)).fetchone()
        if not row:
            # Avoid leaking account existence
            return {"message": "If an account exists for that email, a reset code has been sent."}

        otp_code = _generate_otp()
        conn.execute(
            "UPDATE users SET otp_code = ?, otp_expires_at = ? WHERE id = ?",
            (otp_code, time.time() + OTP_TTL_SECONDS, row[0]),
        )
        conn.commit()

    email_sent = _send_otp_email(email, row[1], otp_code, purpose="Password Reset")
    resp = {"message": "If an account exists for that email, a reset code has been sent."}
    if not email_sent:
        resp["dev_otp"] = otp_code
    return resp


@app.post("/auth/reset_password")
async def reset_password(payload: ResetPasswordRequest):
    email = payload.email.strip().lower()
    code = payload.otp_code.strip()
    _validate_password_strength(payload.new_password)

    with sqlite3.connect(USERS_DB_PATH) as conn:
        row = conn.execute(
            "SELECT id, otp_code, otp_expires_at, token_version FROM users WHERE email = ?",
            (email,),
        ).fetchone()
        if not row or not row[1] or not hmac.compare_digest(code, row[1]):
            raise HTTPException(status_code=400, detail="Invalid or expired password reset code.")
        if (row[2] or 0) < time.time():
            raise HTTPException(status_code=400, detail="Password reset code expired. Please request a new one.")

        new_salt = secrets.token_hex(16)
        new_hash = _hash_password(payload.new_password, new_salt)
        conn.execute(
            """
            UPDATE users
            SET password_hash = ?, salt = ?, is_verified = 1, otp_code = NULL, otp_expires_at = NULL, token_version = ?
            WHERE id = ?
            """,
            (new_hash, new_salt, (row[3] or 1) + 1, row[0]),
        )
        conn.commit()

    return {"message": "Password updated successfully. Please sign in with your new password."}


@app.post("/auth/logout")
async def auth_logout(current_user: dict = Depends(require_auth)):
    with sqlite3.connect(USERS_DB_PATH) as conn:
        conn.execute(
            "UPDATE users SET token_version = token_version + 1 WHERE id = ?",
            (current_user["id"],),
        )
        conn.commit()
    return {"status": "logged_out"}


@app.get("/auth/me")
async def auth_me(current_user: dict = Depends(require_auth)):
    return {"user": current_user}


# --- Core Debate RAG Endpoints ---
@app.post("/evaluate_claim")
async def evaluate_claim(
    request: ClaimRequest,
    raw_request: Request,
    current_user: dict = Depends(require_auth),
):
    client_ip = raw_request.client.host if raw_request.client else "unknown"
    _check_rate_limit(client_ip)

    server_start = time.time()
    print("\n=== 🔍 BACKEND PROFILING STARTED ===")
    print(
        f"⏳ [PROFILE] User: {current_user['email']} | Executing LangGraph | History turns: {len(request.history)} "
        f"| Scope: {request.allowed_docs if request.allowed_docs is not None else 'ALL'}..."
    )

    initial_state = {
        "claim": request.claim,
        "allow_web_search": request.allow_web_search,
        "history": request.history,
        "allowed_docs": request.allowed_docs,
        "owner_id": str(current_user["id"]),
        "text_context": [],
        "web_context": [],
        "retrieved_metadata": [],
        "image_context": [],
        "retrieval_stats": {},
        "needs_web_search": False,
        "final_prompt": "",
        "final_response": "",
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
                "generationConfig": {"temperature": 0.0},
            }

            ttft_val = None
            full_text = ""

            with requests.post(
                url,
                headers={"Content-Type": "application/json"},
                json=payload,
                stream=True,
                timeout=(10, 60),
            ) as res:
                if res.status_code != 200:
                    error_msg = f"Google API Error {res.status_code}: {res.text}"
                    print(f"❌ [PROFILE] {error_msg}")
                    yield f"data: {json.dumps({'type': 'error', 'content': error_msg})}\n\n"
                    return

                for line in res.iter_lines():
                    if line:
                        decoded = line.decode("utf-8")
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
                    "total_s": total_elapsed,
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
async def generate_artifact(
    request: ArtifactRequest,
    current_user: dict = Depends(require_auth),
):
    if not request.metadata:
        return {"status": "success", "image_context": [], "artifacts": []}

    cited_pairs = re.findall(
        r'\[([^\],\n]+\.pdf),\s*Page\s*(\d+)\]\s*:?\s*"([^"]*)"',
        request.full_text,
        re.IGNORECASE,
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
            norm_quote = re.sub(r"\s+", " ", target_quote.replace("- ", "")).strip()[:25]
            for meta in request.metadata:
                norm_chunk = re.sub(r"\s+", " ", meta.get("chunk", "").replace("- ", ""))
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
                source_pdf=best_match["source"],
            )
            if img_path:
                images.append(img_path)
                artifacts.append({
                    "url": img_path,
                    "doc_name": best_match.get("doc_name", cited_doc),
                    "page": str(best_match["page"]),
                })

    prune_old_artifacts(max_files=20)
    return {"status": "success", "image_context": images, "artifacts": artifacts}


@app.get("/documents")
async def list_documents(authorization: Optional[str] = Header(default=None)):
    user = _get_current_user(authorization)
    owner_id = str(user["id"]) if user else None
    paths = list_accessible_doc_paths(owner_id=owner_id)
    return {"documents": [os.path.basename(p) for p in paths]}


def _run_background_ingestion(
    temp_path: str,
    original_filename: str,
    safe_filename: str,
    owner_id: str,
    task_key: str,
):
    try:
        vectors_created = ingest_pdf(temp_path, original_filename=original_filename, owner_id=owner_id)
        INGESTION_TASKS[task_key] = {
            "status": "complete",
            "filename": original_filename,
            "vectors": vectors_created,
            "owner_id": owner_id,
        }
    except Exception as e:
        logging.error(f"Background Ingestion Error ({original_filename}): {str(e)}")
        INGESTION_TASKS[task_key] = {
            "status": "error",
            "filename": original_filename,
            "error": str(e),
            "owner_id": owner_id,
        }
    finally:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass


@app.post("/upload_pdf")
async def upload_pdf(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    current_user: dict = Depends(require_auth),
):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    owner_id = str(current_user["id"])
    safe_filename = os.path.basename(file.filename).replace(" ", "_")
    task_key = f"{owner_id}:{safe_filename}"
    temp_path = f"temp_{owner_id}_{int(time.time())}_{safe_filename}"

    try:
        with open(temp_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        INGESTION_TASKS[task_key] = {
            "status": "processing",
            "filename": file.filename,
            "vectors": 0,
            "owner_id": owner_id,
        }
        background_tasks.add_task(
            _run_background_ingestion, temp_path, file.filename, safe_filename, owner_id, task_key
        )
        return {
            "status": "processing",
            "filename": file.filename,
            "safe_filename": safe_filename,
            "message": "PDF uploaded to your private workspace. Background ONNX embedding started.",
        }
    except Exception as e:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        logging.error(f"Upload Save Error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/ingestion_status")
async def ingestion_status(authorization: Optional[str] = Header(default=None)):
    user = _get_current_user(authorization)
    if not user:
        return {"tasks": {}}
    owner_prefix = f"{user['id']}:"
    user_tasks = {
        k[len(owner_prefix):]: v
        for k, v in INGESTION_TASKS.items()
        if k.startswith(owner_prefix)
    }
    return {"tasks": user_tasks}


@app.delete("/documents/{filename}")
async def delete_document(
    filename: str,
    current_user: dict = Depends(require_auth),
):
    owner_id = str(current_user["id"])
    safe_name = os.path.basename(filename)
    user_file_path = os.path.join(f"data/pdfs/user_{owner_id}", safe_name)
    shared_file_path = os.path.join("data/pdfs/shared", safe_name)

    if not os.path.exists(user_file_path):
        if os.path.exists(shared_file_path):
            raise HTTPException(
                status_code=403,
                detail="Built-in shared classical treatises cannot be deleted.",
            )
        raise HTTPException(status_code=404, detail="File not found in your workspace.")

    try:
        os.remove(user_file_path)
        client.delete(
            collection_name=collection_name,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="source_file",
                            match=models.MatchValue(value=user_file_path),
                        ),
                        models.FieldCondition(
                            key="owner_id",
                            match=models.MatchValue(value=owner_id),
                        ),
                    ]
                )
            ),
        )

        stem = f"u{owner_id}_{os.path.splitext(safe_name)[0]}"
        if os.path.exists("data/figures"):
            for fig_file in os.listdir("data/figures"):
                if fig_file.startswith(f"{stem}_p") and fig_file.endswith(".png"):
                    try:
                        os.remove(os.path.join("data/figures", fig_file))
                    except OSError:
                        pass

        INGESTION_TASKS.pop(f"{owner_id}:{safe_name}", None)
        print(f"🗑️ User {owner_id} deleted {safe_name} and purged its private vectors & figures.")
        return {"status": "success", "message": f"Deleted {safe_name}"}
    except Exception as e:
        print(f"⚠️ Delete Error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


# --- SPA Catch-All Serving Built Vite React UI ---
@app.get("/{full_path:path}", response_class=HTMLResponse)
async def serve_spa(full_path: str):
    dist_index = os.path.join(FRONTEND_DIST, "index.html")
    if os.path.exists(dist_index):
        return FileResponse(dist_index)
    with open("index.html", "r") as f:
        return f.read()

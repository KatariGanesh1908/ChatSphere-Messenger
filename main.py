import os
import uuid
from pathlib import Path
from datetime import datetime, timedelta
import json
import requests

from tavily import TavilyClient
from groq import Groq

from dotenv import load_dotenv

from fastapi import (
    FastAPI,
    Depends,
    HTTPException,
    Request,
    UploadFile,
    File,
    Form
)
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from fastapi.responses import (
    RedirectResponse,
    FileResponse
)

from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from starlette.middleware.sessions import SessionMiddleware

from sqlalchemy.orm import Session

from pydantic import BaseModel, EmailStr, field_validator

from models import (
    User,
    Message,
    MessageAttachment,
    ChatRequest,
    AIConversation,
    AIMessage
)

from database import get_db, Base, engine

from auth import (
    hash_password,
    verify_password,
    generate_otp,
    hash_otp,
    verify_otp
)

from email_utils import send_otp
from logging_config import logger

# Create database tables
Base.metadata.create_all(bind=engine)

load_dotenv()

groq_client = Groq(
    api_key=os.getenv("GROQ_API_KEY")
)
tavily_client = TavilyClient(
    api_key=os.getenv("TAVILY_API_KEY")
)
app = FastAPI(title="Messenger Application")

# Rate limiting configuration
limiter = Limiter(key_func=get_remote_address)

app.state.limiter = limiter

app.add_exception_handler(
    RateLimitExceeded,
    _rate_limit_exceeded_handler
)

logger.info("ChatSphere Messenger backend started successfully")

# Session configuration
SESSION_SECRET = os.getenv("SESSION_SECRET")

if not SESSION_SECRET:
    raise RuntimeError(
        "SESSION_SECRET is missing from the environment."
    )

app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET,
    session_cookie="messenger_session",
    max_age=3600,
    same_site="lax",
    https_only=False  # Local development only
)
# =========================
# FILE UPLOAD CONFIGURATION
# =========================

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB

ALLOWED_EXTENSIONS = {
    # Images
    ".jpg", ".jpeg", ".png", ".gif", ".webp",

    # Documents
    ".pdf", ".doc", ".docx", ".txt",

    # Spreadsheets
    ".xls", ".xlsx", ".csv",

    # Presentations
    ".ppt", ".pptx",

    # Programming files
    ".py"
}
# Static files and templates
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


# =========================
# HOME PAGE
# =========================

@app.get("/")
def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"request": request}
    )


# =========================
# SIGN UP PAGE
# =========================

@app.get("/signup")
def signup_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="signup.html",
        context={"request": request}
    )


# =========================
# SIGN IN PAGE
# =========================

@app.get("/signin")
def signin_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="signin.html",
        context={"request": request}
    )


# =========================
# DASHBOARD PAGE
# =========================

@app.get("/dashboard")
def dashboard_page(request: Request):

    user_id = request.session.get("user_id")

    if not user_id:
        return RedirectResponse(
            url="/signin",
            status_code=303
        )

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "request": request,
            "full_name": request.session.get("full_name")
        }
    )
    
    
@app.get("/requests")
def requests_page(
    request: Request,
    db: Session = Depends(get_db)
):
    if not request.session.get("user_id"):
        return RedirectResponse("/signin", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="requests.html",
        context={
            "full_name": request.session.get("full_name")
        }
    )

@app.get("/chat")
def chat_page(request: Request):
    user_id = request.session.get("user_id")

    if not user_id:
        return RedirectResponse(url="/signin", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="chat.html",
        context={
            "request": request,
            "full_name": request.session.get("full_name")
        }
    )



# =========================
# SIGN UP REQUEST MODEL
# =========================
class SignupRequest(BaseModel):
    full_name: str
    email: EmailStr
    phone: str = ""
    password: str

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if len(value) < 12:
            raise ValueError(
                "Password must contain at least 12 characters."
            )

        if len(value.encode("utf-8")) > 72:
            raise ValueError(
                "Password must not exceed 72 bytes."
            )

        return value


class SigninRequest(BaseModel):
    email: EmailStr
    password: str

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError(
                "Password must not exceed 72 bytes."
            )

        return value
class OTPVerificationRequest(BaseModel):
    email: EmailStr
    otp: str


class ResendOTPRequest(BaseModel):
    email: EmailStr


class MessageRequest(BaseModel):
    receiver_id: int
    message_text: str

# =========================
# SIGN UP API
# =========================


@app.post("/signup")
def signup(data: SignupRequest, db: Session = Depends(get_db)):

    email = str(data.email).strip().lower()
    current_time = datetime.utcnow()

    logger.info("Signup request received for email: %s", email)

    existing_user = db.query(User).filter(
        User.email == email
    ).first()

    if existing_user and existing_user.is_verified:
        raise HTTPException(
            status_code=400,
            detail="Account already exists. Please sign in."
        )

    # 1. Enforce OTP lockout BEFORE allowing another OTP request
    if existing_user and existing_user.otp_locked_until:

        if current_time < existing_user.otp_locked_until:
            remaining = int(
                (
                    existing_user.otp_locked_until - current_time
                ).total_seconds()
            ) + 1

            raise HTTPException(
                status_code=429,
                detail=f"Too many incorrect OTP attempts. Try again in {remaining} seconds."
            )

        # Lockout has expired
        existing_user.otp_locked_until = None
        existing_user.otp_attempts = 0

    # 2. Enforce 60-second resend cooldown
    if (
        existing_user
        and existing_user.otp_last_sent_at
        and current_time < (
            existing_user.otp_last_sent_at + timedelta(seconds=60)
        )
    ):
        remaining = int(
            (
                existing_user.otp_last_sent_at
                + timedelta(seconds=60)
                - current_time
            ).total_seconds()
        ) + 1

        raise HTTPException(
            status_code=429,
            detail=f"Please wait {remaining} seconds before requesting another OTP."
        )

    # 3. Generate and hash OTP
    otp = generate_otp()

    try:
        otp_hash_value = hash_otp(otp)
        password_hash_value = hash_password(data.password)

        if existing_user:
            existing_user.full_name = data.full_name
            existing_user.phone = data.phone
            existing_user.password_hash = password_hash_value
            existing_user.otp_hash = otp_hash_value
            existing_user.otp_expires_at = (
                current_time + timedelta(minutes=5)
            )
            existing_user.otp_attempts = 0
            existing_user.otp_last_sent_at = current_time
            existing_user.otp_locked_until = None
            existing_user.is_verified = False

            new_user = existing_user

        else:
            new_user = User(
                full_name=data.full_name,
                email=email,
                phone=data.phone,
                password_hash=password_hash_value,
                is_verified=False,
                otp_hash=otp_hash_value,
                otp_expires_at=(
                    current_time + timedelta(minutes=5)
                ),
                otp_attempts=0,
                otp_last_sent_at=current_time,
                otp_locked_until=None
            )

            db.add(new_user)

        # 4. Save pending account before sending email
        db.commit()
        db.refresh(new_user)

    except Exception:
        db.rollback()
        logger.exception("Signup database operation failed")

        raise HTTPException(
            status_code=500,
            detail="Unable to process signup. Please try again."
        )

    # 5. Send OTP after database commit
    try:
        send_otp(email, otp)

    except Exception:
        logger.exception("Failed to send signup OTP")

        new_user.otp_hash = None
        new_user.otp_expires_at = None
        new_user.otp_last_sent_at = None
        new_user.otp_attempts = 0

        try:
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("Failed to invalidate undelivered OTP")

        raise HTTPException(
            status_code=500,
            detail="Unable to send OTP. Please try again."
        )

    logger.info("Signup OTP sent successfully")

    return {
        "message": "OTP sent successfully. Please verify your email.",
        "email": email
    }

    


# =========================
# OTP VERIFICATION API
# =========================

@app.post("/verify-otp")
def verify_email_otp(
    data: OTPVerificationRequest,
    db: Session = Depends(get_db)
):

    email = str(data.email).strip().lower()
    otp = data.otp.strip()
    if len(otp) != 6 or not otp.isdigit():
        raise HTTPException(
        status_code=400,
        detail="OTP must contain exactly 6 digits."
    )

    current_time = datetime.utcnow()

    user = db.query(User).filter(
        User.email == email
    ).first()

    if not user:

        raise HTTPException(
            status_code=404,
            detail="Account not found. Please register first."
        )

    if user.is_verified:

        raise HTTPException(
            status_code=400,
            detail="Email is already verified."
        )

    # Check temporary lockout
    if user.otp_locked_until:

        if current_time < user.otp_locked_until:

            remaining = int(
                (
                    user.otp_locked_until - current_time
                ).total_seconds()
            ) + 1

            raise HTTPException(
                status_code=429,
                detail=f"Too many incorrect attempts. Try again in {remaining} seconds."
            )

        # Lockout expired
        user.otp_locked_until = None
        user.otp_attempts = 0
        db.commit()

    if not user.otp_hash or not user.otp_expires_at:

        raise HTTPException(
            status_code=400,
            detail="No active OTP found. Please request a new OTP."
        )

    # Check OTP expiry
    if current_time >= user.otp_expires_at:
        user.otp_hash = None
        user.otp_expires_at = None
        user.otp_attempts = 0

        db.commit()

        raise HTTPException(
            status_code=400,
            detail="OTP has expired. Please request a new OTP."
        )

    # Verify OTP
    if not verify_otp(otp, user.otp_hash):

        user.otp_attempts += 1

        if user.otp_attempts >= 5:

            user.otp_locked_until = (
                current_time + timedelta(minutes=10)
            )

            db.commit()

            raise HTTPException(
                status_code=429,
                detail="Too many incorrect attempts. Verification locked for 10 minutes."
            )

        remaining_attempts = 5 - user.otp_attempts

        db.commit()

        raise HTTPException(
            status_code=400,
            detail=f"Invalid OTP. {remaining_attempts} attempts remaining."
        )

    # Successful verification
    user.is_verified = True

    # Invalidate OTP
    user.otp_hash = None
    user.otp_expires_at = None
    user.otp_attempts = 0
    user.otp_last_sent_at = None
    user.otp_locked_until = None

    db.commit()

    logger.info("Email verification successful")

    return {
        "message": "Email verified successfully! You can now sign in."
    }

# =========================
# RESEND OTP API
# =========================

@app.post("/resend-otp")
def resend_otp(
    data: ResendOTPRequest,
    db: Session = Depends(get_db)
):

    email = str(data.email).strip().lower()
    current_time = datetime.utcnow()

    user = db.query(User).filter(
        User.email == email
    ).first()

    if not user:
        raise HTTPException(
            status_code=404,
            detail="Account not found. Please register first."
        )

    if user.is_verified:
        raise HTTPException(
            status_code=400,
            detail="Email is already verified. Please sign in."
        )

    # 1. Check temporary OTP lockout
    if user.otp_locked_until:

        if current_time < user.otp_locked_until:
            remaining = int(
                (
                    user.otp_locked_until - current_time
                ).total_seconds()
            ) + 1

            raise HTTPException(
                status_code=429,
                detail=f"Too many incorrect attempts. Try again in {remaining} seconds."
            )

        # Lockout expired
        user.otp_locked_until = None
        user.otp_attempts = 0

    # 2. Check resend cooldown
    if user.otp_last_sent_at:

        cooldown_end = (
            user.otp_last_sent_at + timedelta(seconds=60)
        )

        if current_time < cooldown_end:
            remaining = int(
                (cooldown_end - current_time).total_seconds()
            ) + 1

            raise HTTPException(
                status_code=429,
                detail=f"Please wait {remaining} seconds before requesting another OTP."
            )

    # 3. Generate new OTP
    otp = generate_otp()

    try:
        user.otp_hash = hash_otp(otp)
        user.otp_expires_at = (
            current_time + timedelta(minutes=5)
        )
        user.otp_attempts = 0
        user.otp_last_sent_at = current_time

        db.commit()

    except Exception:
        db.rollback()
        logger.exception("Failed to prepare OTP resend")

        raise HTTPException(
            status_code=500,
            detail="Unable to process OTP request. Please try again."
        )

    # 4. Send email
    try:
        send_otp(email, otp)

    except Exception:
        logger.exception("Failed to send resent OTP")

        user.otp_hash = None
        user.otp_expires_at = None
        user.otp_last_sent_at = None
        user.otp_attempts = 0

        try:
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("Failed to invalidate undelivered resent OTP")

        raise HTTPException(
            status_code=500,
            detail="Unable to send OTP. Please try again."
        )

    logger.info("OTP resent successfully")

    return {
        "message": "A new OTP has been sent to your email."
    }


# =========================
# SIGN IN API
# =========================

@app.post("/signin")
@limiter.limit("5/minute")
def signin(
    data: SigninRequest,
    request: Request,
    db: Session = Depends(get_db)
):

    email = str(data.email).strip().lower()
    logger.info("Login attempt received for email: %s", email)
    user = db.query(User).filter(
        User.email == email
    ).first()

    if not user or not verify_password(
        data.password,
        user.password_hash
    ):
        logger.warning("Login failed: invalid credentials for %s", email)
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password."
        )
    if not user.is_verified:
        logger.warning("Login blocked: email not verified for %s", email)
        raise HTTPException(
            status_code=403,
            detail="Please verify your email before signing in."
    )
        
 

    # Create login session
    request.session.clear()
    request.session["user_id"] = user.user_id
    request.session["full_name"] = user.full_name
    
    logger.info("User login successful: %s", email)

    return {
        "message": "Login successful!",
        "user_id": user.user_id,
        "full_name": user.full_name,
        "email": user.email
    }
    
    


# =========================
# LOGOUT API
# =========================

@app.post("/logout")
def logout(request: Request):

    request.session.clear()

    return {
        "message": "Logged out successfully!"
    }
@app.post("/send-message")

def send_message(
    data: MessageRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    sender_id = request.session.get("user_id")
    logger.info(
    f"Message request received | Sender ID: {sender_id} | Receiver ID: {data.receiver_id}"
)

    if not sender_id:
        logger.warning("Message sending failed: User is not logged in")
        raise HTTPException(
            status_code=401,
            detail="Please login first"
        )

    receiver = db.query(User).filter(
        User.user_id == data.receiver_id,
        User.is_verified == True
    ).first()

    if not receiver:
        logger.warning(
            f"Message sending failed: Receiver ID {data.receiver_id} not found"
            )
        raise HTTPException(
            status_code=404,
            detail="Receiver not found"
        )

    if sender_id == data.receiver_id:
        logger.warning(
            f"Message sending rejected: User {sender_id} attempted to message themselves"
            )
        raise HTTPException(
            status_code=400,
            detail="You cannot message yourself."
        )

    if not data.message_text.strip():
        logger.warning(
            f"Message sending failed: Empty message from user {sender_id}"
            )
        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty"
        )

    accepted_request = db.query(ChatRequest).filter(
        ChatRequest.status == "accepted",
        (
            (ChatRequest.sender_id == sender_id) &
            (ChatRequest.receiver_id == data.receiver_id)
        ) |
        (
            (ChatRequest.sender_id == data.receiver_id) &
            (ChatRequest.receiver_id == sender_id)
        )
    ).first()

    if not accepted_request:
        logger.warning(
            f"Message sending rejected: Chat request not accepted | Sender: {sender_id} | Receiver: {data.receiver_id}"
            )
        raise HTTPException(
            status_code=403,
            detail="Chat request must be accepted before messaging."
        )

    new_message = Message(
        sender_id=sender_id,
        receiver_id=data.receiver_id,
        message_text=data.message_text
    )

    db.add(new_message)
    db.commit()
    db.refresh(new_message)
    logger.info(
        f"Message sent successfully | Message ID: {new_message.message_id} | Sender: {sender_id} | Receiver: {data.receiver_id}"
        
)

    return {
        "message": "Message sent successfully!",
        "message_id": new_message.message_id
    }

    


@app.get("/get-messages/{receiver_id}")
def get_messages(
    receiver_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    sender_id = request.session.get("user_id")

    if not sender_id:
        raise HTTPException(
            status_code=401,
            detail="Please login first"
        )

    # Verify accepted chat request
    accepted_request = db.query(ChatRequest).filter(
        ChatRequest.status == "accepted",
        (
            (ChatRequest.sender_id == sender_id) &
            (ChatRequest.receiver_id == receiver_id)
        ) |
        (
            (ChatRequest.sender_id == receiver_id) &
            (ChatRequest.receiver_id == sender_id)
        )
    ).first()

    if not accepted_request:
        raise HTTPException(
            status_code=403,
            detail="You must accept a chat request before viewing messages."
        )

    # Retrieve messages
    messages = db.query(Message).filter(
        (
            (Message.sender_id == sender_id) &
            (Message.receiver_id == receiver_id)
        ) |
        (
            (Message.sender_id == receiver_id) &
            (Message.receiver_id == sender_id)
        )
    ).order_by(Message.created_at.asc()).all()

    result = []

    for message in messages:

        # Retrieve attachments for each message
        attachments = db.query(MessageAttachment).filter(
            MessageAttachment.message_id == message.message_id
        ).all()

        attachment_data = []

        for attachment in attachments:
            attachment_data.append({
                "attachment_id": attachment.attachment_id,
                "file_name": attachment.file_name,
                "file_type": attachment.file_type,
                "file_size": attachment.file_size,
                "download_url": (
                    f"/download-file/{attachment.attachment_id}"
                )
            })

        result.append({
            "message_id": message.message_id,
            "sender_id": message.sender_id,
            "receiver_id": message.receiver_id,
            "message_text": message.message_text,
            "created_at": str(message.created_at),
            "attachments": attachment_data
        })

    return result


@app.get("/users")
def get_users(
    request: Request,
    search: str = "",
    db: Session = Depends(get_db)
):
    current_user_id = request.session.get("user_id")

    if not current_user_id:
        raise HTTPException(
            status_code=401,
            detail="Please login first"
        )

    users_query = db.query(User).filter(
        User.user_id != current_user_id,
        User.is_verified == True
    )

    if search.strip():
        users_query = users_query.filter(
            (
                User.full_name.ilike(f"%{search.strip()}%")
            ) |
            (
                User.email.ilike(f"%{search.strip()}%")
            )
        )

    users = users_query.all()

    result = []

    for user in users:

        chat_request = db.query(ChatRequest).filter(
            (
                (ChatRequest.sender_id == current_user_id) &
                (ChatRequest.receiver_id == user.user_id)
            ) |
            (
                (ChatRequest.sender_id == user.user_id) &
                (ChatRequest.receiver_id == current_user_id)
            )
        ).first()

        status = "none"
        request_direction = None

        if chat_request:
            status = chat_request.status

            if chat_request.sender_id == current_user_id:
                request_direction = "sent"
            else:
                request_direction = "received"

        result.append({
    "user_id": user.user_id,
    "full_name": user.full_name,
    "email": user.email,
    "status": status,
    "request_direction": request_direction,
    "request_id": chat_request.request_id if chat_request else None
})

    return result



@app.post("/send-request/{receiver_id}")
def send_chat_request(
    receiver_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    sender_id = request.session.get("user_id")

    if not sender_id:
        raise HTTPException(status_code=401, detail="Please sign in.")

    if sender_id == receiver_id:
        raise HTTPException(
            status_code=400,
            detail="You cannot send a request to yourself."
        )

    receiver = db.query(User).filter(
        User.user_id == receiver_id,
        User.is_verified == True
    ).first()

    if not receiver:
        raise HTTPException(
            status_code=404,
            detail="User not found."
        )

    existing = db.query(ChatRequest).filter(
        ChatRequest.sender_id == sender_id,
        ChatRequest.receiver_id == receiver_id
    ).first()

    reverse = db.query(ChatRequest).filter(
        ChatRequest.sender_id == receiver_id,
        ChatRequest.receiver_id == sender_id
    ).first()

    if existing and existing.status == "pending":
        raise HTTPException(
            status_code=400,
            detail="Request already sent."
        )

    if reverse and reverse.status == "pending":
        raise HTTPException(
            status_code=400,
            detail="This user has already sent you a request."
        )

    if existing and existing.status == "accepted":
        raise HTTPException(
            status_code=400,
            detail="You are already connected."
        )

    if reverse and reverse.status == "accepted":
        raise HTTPException(
            status_code=400,
            detail="You are already connected."
        )

    if existing:
        db.delete(existing)

    if reverse:
        db.delete(reverse)

    new_request = ChatRequest(
        sender_id=sender_id,
        receiver_id=receiver_id,
        status="pending"
    )

    db.add(new_request)
    db.commit()

    return {"message": "Chat request sent successfully!"}

@app.get("/received-requests")
def get_received_requests(
    request: Request,
    db: Session = Depends(get_db)
):
    user_id = request.session.get("user_id")

    if not user_id:
        raise HTTPException(
            status_code=401,
            detail="Please sign in."
        )

    requests = db.query(ChatRequest).filter(
        ChatRequest.receiver_id == user_id,
        ChatRequest.status == "pending"
    ).all()

    result = []

    for chat_request in requests:
        sender = db.query(User).filter(
            User.user_id == chat_request.sender_id
        ).first()

        if sender:
            result.append({
                "request_id": chat_request.request_id,
                "sender_id": sender.user_id,
                "sender_name": sender.full_name,
                "sender_email": sender.email,
                "status": chat_request.status
            })

    return result

@app.post("/accept-request/{request_id}")
def accept_chat_request(
    request_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    user_id = request.session.get("user_id")

    if not user_id:
        raise HTTPException(
            status_code=401,
            detail="Please sign in."
        )

    chat_request = db.query(ChatRequest).filter(
        ChatRequest.request_id == request_id,
        ChatRequest.receiver_id == user_id,
        ChatRequest.status == "pending"
    ).first()

    if not chat_request:
        raise HTTPException(
            status_code=404,
            detail="Chat request not found."
        )

    chat_request.status = "accepted"
    db.commit()

    return {"message": "Chat request accepted! You can now chat."}

@app.post("/reject-request/{request_id}")
def reject_chat_request(
    request_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    user_id = request.session.get("user_id")

    if not user_id:
        raise HTTPException(
            status_code=401,
            detail="Please sign in."
        )

    chat_request = db.query(ChatRequest).filter(
        ChatRequest.request_id == request_id,
        ChatRequest.receiver_id == user_id,
        ChatRequest.status == "pending"
    ).first()

    if not chat_request:
        raise HTTPException(
            status_code=404,
            detail="Chat request not found."
        )

    chat_request.status = "rejected"
    db.commit()

    return {"message": "Chat request rejected."}

# =====================================
# WEB SEARCH DECISION
# =====================================

def requires_web_search(message: str) -> bool:

    keywords = [
        "latest",
        "most recent",
        "recent",
        "current",
        "today",
        "yesterday",
        "now",
        "live",
        "breaking",
        "scorecard",
        "full scorecard",
        "live score",
        "cricket score",
        "match result",
        "last match",
        "previous match",
        "innings",
        "batting figures",
        "bowling figures",
        "points table",
        "team ranking",
        "player stats",
        "who won",
        "match schedule",
        "upcoming match",
        "latest news",
        "weather",
        "stock price",
        "share price",
        "exchange rate",
        "current price",
        "availability",
        "election results"
    ]

    message = message.lower().strip()

    return any(keyword in message for keyword in keywords)


# =====================================
# OLLAMA AI ASSISTANT
# =====================================

@app.post("/api/ai/chat")
def ai_chat(
    data: dict,
    request: Request,
    db: Session = Depends(get_db)
):

    # =====================================
    # STEP 1: CHECK LOGIN
    # =====================================

    user_id = request.session.get("user_id")

    logger.info(
        f"AI request received | User ID: {user_id}"
    )

    if not user_id:
        raise HTTPException(
            status_code=401,
            detail="Please login first."
        )

    message = data.get("message", "").strip()

    if not message:
        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty."
        )

    if len(message) > 4000:
        raise HTTPException(
            status_code=400,
            detail="Message is too long."
        )

    # =====================================
    # STEP 2: GET OR CREATE CONVERSATION
    # =====================================

    conversation_id = data.get("conversation_id")

    if conversation_id is None:

        conversation = AIConversation(
            user_id=user_id,
            title=message[:60]
        )

        db.add(conversation)
        db.commit()
        db.refresh(conversation)

        logger.info(
            f"AI conversation created | User ID: {user_id} "
            f"| Conversation ID: {conversation.conversation_id}"
        )

    else:

        try:
            conversation_id = int(conversation_id)

        except (ValueError, TypeError):
            raise HTTPException(
                status_code=400,
                detail="Invalid conversation ID."
            )

        conversation = db.query(AIConversation).filter(
            AIConversation.conversation_id == conversation_id,
            AIConversation.user_id == user_id
        ).first()

        if not conversation:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found."
            )

    conversation_id = conversation.conversation_id

    # =====================================
    # STEP 3: RETRIEVE CONVERSATION HISTORY
    # =====================================

    previous_messages = db.query(AIMessage).filter(
        AIMessage.conversation_id == conversation_id
    ).order_by(
        AIMessage.message_id.desc()
    ).limit(20).all()

    previous_messages.reverse()

    # Save current user message

    user_record = AIMessage(
        conversation_id=conversation_id,
        role="user",
        content=message
    )

    db.add(user_record)
    db.commit()

    # =====================================
    # STEP 4: DECIDE WHETHER WEB SEARCH
    # IS REQUIRED
    # =====================================

    web_context = ""
    sources = []
    web_search_used = False

    force_search = requires_web_search(message)

    needs_web_search = False
    search_query = ""

    lower_message = message.lower()

    cricket_keywords = [
        "cricket",
        "scorecard",
        "t20",
        "odi",
        "test match",
        "innings",
        "batting",
        "bowling",
        "wicket",
        "ipl",
        "icc",
        "bcci",
        "india vs sri lanka",
        "india vs australia",
        "india vs pakistan",
        "match result",
        "last match",
        "previous match"
    ]

    is_cricket_query = any(
        keyword in lower_message
        for keyword in cricket_keywords
    )

    # Decide whether to search.

    if force_search:

        needs_web_search = True
        search_query = message

        logger.info(
            f"Forced web search | User ID: {user_id} "
            f"| Cricket query: {is_cricket_query}"
        )

    else:

        try:

            history_context = []

            for old_message in previous_messages[-6:]:

                history_context.append({
                    "role": old_message.role,
                    "content": old_message.content[:1500]
                })

            search_decision_messages = [
                {
                    "role": "system",
                    "content": """
You are an intelligent search decision assistant.

Decide whether the user's question requires current
information from the internet.

Search for:
- Recent news and events.
- Current sports information.
- Current prices and availability.
- Weather and changing information.
- Follow-up questions that depend on recent search results.

Do not search for ordinary programming explanations
or general knowledge questions.

Return only valid JSON:

{
    "needs_web_search": true,
    "search_query": "specific search query"
}
"""
                }
            ]

            search_decision_messages.extend(history_context)

            search_decision_messages.append({
                "role": "user",
                "content": message
            })

            decision_response = (
                groq_client.chat.completions.create(
                    model="openai/gpt-oss-120b",
                    messages=search_decision_messages,
                    max_completion_tokens=250
                )
            )

            decision_text = (
                decision_response.choices[0].message.content or ""
            ).strip()

            json_start = decision_text.find("{")
            json_end = decision_text.rfind("}")

            if json_start == -1 or json_end == -1:
                raise ValueError(
                    "Invalid search decision returned by AI"
                )

            decision = json.loads(
                decision_text[json_start:json_end + 1]
            )

            needs_web_search = decision.get(
                "needs_web_search", False
            )

            search_query = decision.get(
                "search_query", ""
            )

            if not isinstance(needs_web_search, bool):
                raise ValueError(
                    "Invalid search decision type"
                )

            if not isinstance(search_query, str):
                raise ValueError(
                    "Invalid search query type"
                )

        except Exception:

            logger.exception(
                "Groq search decision failed | User ID: %s",
                user_id
            )

    # =====================================
    # STEP 4.1: MULTIPLE TARGETED SEARCHES
    # =====================================

    if needs_web_search:

        if not search_query.strip():
            search_query = message

        if is_cricket_query:

            search_queries = [
                f"{search_query} official cricket full scorecard",
                f"{search_query} batting scorecard bowling figures",
                f"{search_query} ESPNcricinfo Cricbuzz scorecard"
            ]

        else:

            search_queries = [
                search_query.strip()
            ]

        collected_results = []
        seen_urls = set()

        # Search each query.

        for query in search_queries:

            try:

                search_response = tavily_client.search(
                    query=query,
                    search_depth="advanced",
                    max_results=5,
                    include_answer=True
                )

                results = search_response.get(
                    "results", []
                )

                tavily_answer = search_response.get(
                    "answer", ""
                )

                if tavily_answer:

                    collected_results.append(
                        f"\nSEARCH QUERY: {query}\n"
                        f"TAVILY ANSWER:\n"
                        f"{tavily_answer}\n"
                    )

                for item in results:

                    title = item.get("title", "")
                    content = item.get("content", "")
                    url = item.get("url", "")

                    if not url or url in seen_urls:
                        continue

                    seen_urls.add(url)

                    collected_results.append(
                        f"\nTitle: {title}\n"
                        f"Content: {content[:3000]}\n"
                        f"URL: {url}\n"
                    )

                    sources.append({
                        "title": title,
                        "url": url
                    })

                logger.info(
                    f"Tavily query completed | User ID: {user_id} "
                    f"| Results: {len(results)} "
                    f"| Query: {query}"
                )

            except Exception:

                logger.exception(
                    "Tavily individual search failed | "
                    "User ID: %s | Query: %s",
                    user_id,
                    query
                )

        # Combine results.

        if collected_results:

            web_context = (
                "\n\nWEB SEARCH RESULTS:\n"
                "Information retrieved from multiple searches:\n"
                + "\n".join(collected_results)
            )

            web_search_used = True

            logger.info(
                f"Multiple web searches completed | "
                f"User ID: {user_id} "
                f"| Unique sources: {len(sources)} "
                f"| Queries: {len(search_queries)}"
            )

        else:

            web_context = (
                "Web search was attempted, but no usable results "
                "were returned. Do not claim that current "
                "information has been verified. Do not invent "
                "scores, statistics or dates. Explain that "
                "the information could not be confirmed."
            )

            logger.warning(
                "No usable web results | User ID: %s",
                user_id
            )

    else:

        logger.info(
            f"Web search not required | User ID: {user_id}"
        )

    # =====================================
    # STEP 5: PREPARE AI INSTRUCTIONS
    # =====================================

    system_message = {
        "role": "system",
        "content": """
You are ChatSphere AI, an intelligent and accurate assistant.

Use supplied web search results as the primary source
for current information.

Never invent facts, scores, statistics or dates.

CRICKET SCORECARD RULES:

1. Identify the correct match, teams, format and date.
2. Separate individual batter scores from fall-of-wicket scores.
3. Never interpret fall-of-wicket scores as batter runs.
4. Check the innings total against individual scores and extras.
5. Include runs, balls, fours, sixes and strike rate when available.
6. Include bowling statistics when available.
7. Clearly identify not-out batters.
8. Never guess missing statistics.
9. Prefer official and reliable sources.
10. Do not combine statistics from different matches.

CONVERSATION RULES:

- Understand follow-up questions.
- Give clear, structured answers.
- Include source URLs when available.
- Explain when current information cannot be verified.

CRICKET AND SPORTS ANSWER RULES:

1. For latest, recent, last match and scorecard questions,
   use web search.

2. Prefer official cricket sources such as BCCI, ICC
   and recognised cricket scorecard providers.

3. Verify the match date before calling a match the latest.

4. Use actual individual batting and bowling figures
   from retrieved scorecards.

5. Never invent missing runs, balls, wickets, extras,
   strike rates or fall-of-wicket details.

6. If a source contains only team totals, do not present
   it as a complete scorecard.

7. If full details cannot be verified, clearly explain
   which details are unavailable.

8. Never present an older match as the latest match.
"""
    }

    # =====================================
    # STEP 6: BUILD CONVERSATION HISTORY
    # =====================================

    chat_messages = [system_message]

    for old_message in previous_messages:

        chat_messages.append({
            "role": old_message.role,
            "content": old_message.content
        })

    current_message = f"""
User question:
{message}

{web_context}

IMPORTANT:
- Verify current information using supplied search results.
- Previous AI answers are context, not verified facts.
- Prefer reliable and official sources.
- Do not invent facts or statistics.
- Include relevant source URLs when available.
- If reliable evidence is insufficient, say so.

Answer in simple, clear and neatly formatted language.
"""

    chat_messages.append({
        "role": "user",
        "content": current_message
    })

    # =====================================
    # STEP 7: TRY GROQ FIRST
    # =====================================

    try:

        response = groq_client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=chat_messages,
            max_completion_tokens=1500
        )

        answer = response.choices[0].message.content

        if not answer:
            raise ValueError(
                "Groq returned an empty response."
            )

        model_name = (
            "Groq + Tavily"
            if web_search_used
            else "Groq"
        )

        logger.info(
            f"Groq AI response generated successfully "
            f"| User ID: {user_id}"
        )

    except Exception as groq_error:

        logger.exception(
            f"Groq AI failed; switching to Ollama "
            f"| User ID: {user_id}"
        )

        # =====================================
        # STEP 8: OLLAMA BACKUP
        # =====================================

        try:

            response = requests.post(
                "http://127.0.0.1:11434/api/chat",
                json={
                    "model": "llama3.2:3b",
                    "messages": chat_messages,
                    "stream": False
                },
                timeout=120
            )

            response.raise_for_status()

            result = response.json()

            answer = result.get(
                "message", {}
            ).get("content")

            if not answer:
                raise ValueError(
                    "Ollama returned an empty or invalid response."
                )

            model_name = (
                "Ollama Backup + Tavily"
                if web_search_used
                else "Ollama Backup"
            )

            logger.info(
                f"Ollama backup generated AI response "
                f"| User ID: {user_id}"
            )

        except Exception as ollama_error:

            logger.exception(
                f"Ollama backup failed | User ID: {user_id}"
            )

            logger.error(
                "Both AI providers failed. "
                "Groq: %s | Ollama: %s",
                str(groq_error),
                str(ollama_error)
            )

            raise HTTPException(
                status_code=503,
                detail="Both Groq and Ollama are unavailable."
            )

    # =====================================
    # STEP 9: SAVE AI RESPONSE
    # =====================================

    ai_record = AIMessage(
        conversation_id=conversation_id,
        role="assistant",
        content=answer
    )

    db.add(ai_record)
    db.commit()
    db.refresh(ai_record)

    logger.info(
        f"AI conversation completed successfully "
        f"| User ID: {user_id} "
        f"| Conversation ID: {conversation_id} "
        f"| Model: {model_name}"
    )

    # =====================================
    # STEP 10: RETURN RESPONSE
    # =====================================

    return {
        "answer": answer,
        "model": model_name,
        "web_search": web_search_used,
        "sources": sources,
        "conversation_id": conversation_id
    }

from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from sqlalchemy.orm import Session
from pydantic import BaseModel, EmailStr
from datetime import datetime, timedelta

from models import User, Message, ChatRequest
from database import get_db
from auth import (
    hash_password,
    verify_password,
    generate_otp,
    hash_otp,
    verify_otp
)
from email_utils import send_otp


app = FastAPI(title="Messenger Application")

# Session configuration
app.add_middleware(
    SessionMiddleware,
    secret_key="change-this-to-a-long-random-secret-key-123456",
    session_cookie="messenger_session",
    max_age=3600,
    same_site="lax",
    https_only=False
)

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


# =========================
# SIGN IN REQUEST MODEL
# =========================

class SigninRequest(BaseModel):
    email: EmailStr
    password: str

class OTPVerificationRequest(BaseModel):
    email: EmailStr
    otp: str

class MessageRequest(BaseModel):
    receiver_id: int
    message_text: str
# =========================
# SIGN UP API
# =========================


@app.post("/signup")
def signup(data: SignupRequest, db: Session = Depends(get_db)):

    email = str(data.email).strip().lower()

    existing_user = db.query(User).filter(
        User.email == email
    ).first()

    if existing_user and existing_user.is_verified:
        raise HTTPException(
            status_code=400,
            detail="Account already exists. Please sign in."
        )

    otp = generate_otp()

    try:
        send_otp(email, otp)
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Unable to send OTP. Please try again."
        )

    if existing_user:
        existing_user.full_name = data.full_name
        existing_user.phone = data.phone
        existing_user.password_hash = hash_password(data.password)
        existing_user.otp_hash = hash_otp(otp)
        existing_user.otp_expires_at = datetime.utcnow() + timedelta(minutes=5)
        existing_user.is_verified = False
        new_user = existing_user

    else:
        new_user = User(
            full_name=data.full_name,
            email=email,
            phone=data.phone,
            password_hash=hash_password(data.password),
            otp_hash=hash_otp(otp),
            otp_expires_at=datetime.utcnow() + timedelta(minutes=5),
            is_verified=False
        )

        db.add(new_user)

    db.commit()
    db.refresh(new_user)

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

    if not user.otp_hash or not user.otp_expires_at:
        raise HTTPException(
            status_code=400,
            detail="No OTP found. Please register again."
        )

    if datetime.utcnow() > user.otp_expires_at:
        user.otp_hash = None
        user.otp_expires_at = None
        db.commit()

        raise HTTPException(
            status_code=400,
            detail="OTP has expired. Please register again."
        )

    if not verify_otp(data.otp, user.otp_hash):
        raise HTTPException(
            status_code=400,
            detail="Invalid OTP. Please try again."
        )

    # Activate the account
    user.is_verified = True

    # Clear OTP so it cannot be reused
    user.otp_hash = None
    user.otp_expires_at = None

    db.commit()

    return {
        "message": "Email verified successfully! You can now sign in."
    }



# =========================
# SIGN IN API
# =========================

@app.post("/signin")
def signin(
    data: SigninRequest,
    request: Request,
    db: Session = Depends(get_db)
):

    email = str(data.email).strip().lower()

    user = db.query(User).filter(
        User.email == email
    ).first()

    if not user or not verify_password(
        data.password,
        user.password_hash
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password."
        )
    if not user.is_verified:
        raise HTTPException(
            status_code=403,
            detail="Please verify your email before signing in."
    )
        
 

    # Create login session
    request.session.clear()
    request.session["user_id"] = user.user_id
    request.session["full_name"] = user.full_name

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

    if not sender_id:
        raise HTTPException(
            status_code=401,
            detail="Please login first"
        )

    receiver = db.query(User).filter(
        User.user_id == data.receiver_id,
        User.is_verified == True
    ).first()

    if not receiver:
        raise HTTPException(
            status_code=404,
            detail="Receiver not found"
        )

    if sender_id == data.receiver_id:
        raise HTTPException(
            status_code=400,
            detail="You cannot message yourself."
        )

    if not data.message_text.strip():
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

    return [
        {
            "sender_id": message.sender_id,
            "receiver_id": message.receiver_id,
            "message_text": message.message_text,
            "created_at": str(message.created_at)
        }
        for message in messages
    ]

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
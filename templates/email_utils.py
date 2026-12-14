
import os
import smtplib
from email.message import EmailMessage
from dotenv import load_dotenv

load_dotenv()

GMAIL_ADDRESS = os.getenv("GMAIL_ADDRESS")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD")


def send_otp(receiver_email, otp):
    if not GMAIL_ADDRESS or not GMAIL_APP_PASSWORD:
        raise ValueError("Gmail credentials are missing in .env")

    message = EmailMessage()
    message["Subject"] = "Messenger - Email Verification OTP"
    message["From"] = GMAIL_ADDRESS
    message["To"] = receiver_email

    message.set_content(f"""
Hello!

Welcome to Messenger.

Your email verification code is:

{otp}

This code will expire in 5 minutes.

Please do not share this code with anyone.

Thank you,
Messenger Team
""")

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
        server.send_message(message)

    return True

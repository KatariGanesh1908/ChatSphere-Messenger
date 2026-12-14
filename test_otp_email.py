
from auth import generate_otp
from email_utils import send_otp

receiver_email = input("Enter your email address: ")

otp = generate_otp()

try:
    send_otp(receiver_email, otp)
    print("OTP email sent successfully!")
    print("Generated OTP:", otp)
except Exception as error:
    print("Email sending failed!")
    print(error)

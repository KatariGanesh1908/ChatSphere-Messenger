import traceback
from email_utils import send_otp

receiver_email = input("Enter your email address: ")

test_otp = "G7@kP2#x"

try:
    send_otp(receiver_email, test_otp)
    print("Email sent successfully!")

except Exception:
    print("Email sending failed!")
    traceback.print_exc()

from email_utils import send_otp

receiver_email = input("Enter the email address to receive the test email: ")

test_otp = "G7@kP2#x"

try:
    send_otp(receiver_email, test_otp)
    print("Email sent successfully!")
    print("Please check your inbox.")
except Exception as e:
    print("Email sending failed!")
    print("Error:", e)

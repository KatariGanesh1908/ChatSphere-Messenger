
from auth import generate_otp

for i in range(5):
    otp = generate_otp()

    print("Generated OTP:", otp)
    print("Length:", len(otp))
    print("Has uppercase:", any(c.isupper() for c in otp))
    print("Has number:", any(c.isdigit() for c in otp))
    print("Has special character:", any(c in "@#$%&*!" for c in otp))
    print("------------------------")

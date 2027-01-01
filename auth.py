
import secrets
import string
from passlib.context import CryptContext

# Password and OTP hashing configuration
pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto"
)

# Hash password
def hash_password(password: str):
    return pwd_context.hash(password)

# Verify password
def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)


# Generate a 6-digit numeric OTP
def generate_otp():
    return "".join(
        secrets.choice(string.digits)
        for _ in range(6)
    )


# Hash OTP
def hash_otp(otp: str):
    return pwd_context.hash(otp)

# Verify OTP
def verify_otp(plain_otp, hashed_otp):
    return pwd_context.verify(plain_otp, hashed_otp)

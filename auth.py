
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


# Generate an 8-character OTP
def generate_otp():
    uppercase = secrets.choice(string.ascii_uppercase)
    number = secrets.choice(string.digits)
    special = secrets.choice("@#$%&*!")

    all_characters = (
        string.ascii_letters +
        string.digits +
        "@#$%&*! "
    ).replace(" ", "")

    remaining = [
        secrets.choice(all_characters)
        for _ in range(5)
    ]

    otp_characters = [
        uppercase,
        number,
        special
    ] + remaining

    secrets.SystemRandom().shuffle(otp_characters)

    return "".join(otp_characters)


# Hash OTP
def hash_otp(otp: str):
    return pwd_context.hash(otp)

# Verify OTP
def verify_otp(plain_otp, hashed_otp):
    return pwd_context.verify(plain_otp, hashed_otp)

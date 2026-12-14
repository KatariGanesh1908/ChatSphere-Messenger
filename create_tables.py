
from database import engine, Base
from models import User

# Create all database tables
Base.metadata.create_all(bind=engine)

print("Database tables created successfully!")

from database import engine, Base
from models import User, Message

Base.metadata.create_all(bind=engine)

print("Database tables created successfully!")
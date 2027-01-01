from database import engine, Base
import models


def create_tables():
    """Create database tables that do not already exist."""
    Base.metadata.create_all(bind=engine)
    print("ChatSphere database tables created successfully!")


if __name__ == "__main__":
    create_tables()
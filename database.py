
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.exc import SQLAlchemyError

# Database location
DATABASE_URL = "sqlite:///./messenger.db"

# Create database engine
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False}
)

# Create database session
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

# Base class for database tables
Base = declarative_base()

# Database connection function

def get_db():
    db = SessionLocal()

    try:
        yield db

    except SQLAlchemyError as error:
        logger.exception(
            "DATABASE ERROR | "
            "Error Type: %s | "
            "Error Details: %s",
            type(error).__name__,
            str(error)
        )

        db.rollback()
        raise

    finally:
        db.close()

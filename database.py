
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.exc import SQLAlchemyError

from logging_config import logger


# Database location
DATABASE_URL = "sqlite:///./messenger.db"


# Create database engine
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False}
)
# Enable SQLite foreign-key enforcement on every connection
@event.listens_for(engine, "connect")
def enable_foreign_keys(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()

    cursor.execute("PRAGMA foreign_keys=ON")

    cursor.close()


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
            "DATABASE ERROR | Error Type: %s | Error Details: %s",
            type(error).__name__,
            str(error)
        )

        db.rollback()
        raise

    finally:
        db.close()

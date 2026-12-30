
from sqlalchemy import inspect, text
from database import engine

inspector = inspect(engine)

existing_columns = [
    column["name"]
    for column in inspector.get_columns("users")
]

with engine.connect() as connection:
    
        # Create message attachments table
    connection.execute(
        text("""
            CREATE TABLE IF NOT EXISTS message_attachments (
                attachment_id INTEGER PRIMARY KEY AUTOINCREMENT,
                message_id INTEGER NOT NULL,
                file_name VARCHAR(255) NOT NULL,
                file_path VARCHAR(500) NOT NULL,
                file_type VARCHAR(100) NOT NULL,
                file_size INTEGER NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (message_id)
                    REFERENCES messages(message_id)
            )
        """)
    )

    if "is_verified" not in existing_columns:
        connection.execute(
            text("ALTER TABLE users ADD COLUMN is_verified BOOLEAN NOT NULL DEFAULT 0")
        )

    if "otp_hash" not in existing_columns:
        connection.execute(
            text("ALTER TABLE users ADD COLUMN otp_hash VARCHAR(255)")
        )

    if "otp_expires_at" not in existing_columns:
        connection.execute(
            text("ALTER TABLE users ADD COLUMN otp_expires_at DATETIME")
        )

    connection.commit()

print("Database updated successfully!")

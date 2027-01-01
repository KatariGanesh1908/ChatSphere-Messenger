
from sqlalchemy import inspect, text
from database import engine


def update_database():

    with engine.begin() as connection:

        inspector = inspect(connection)

        # Verify that the users table exists
        if not inspector.has_table("users"):
            raise RuntimeError(
                "Users table does not exist. Run create_tables.py first."
            )

        existing_columns = {
            column["name"]
            for column in inspector.get_columns("users")
        }

        # Create message attachments table if missing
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

        # Existing email verification fields
        migrations = {
            "is_verified": """
                ALTER TABLE users
                ADD COLUMN is_verified BOOLEAN NOT NULL DEFAULT 0
            """,

            "otp_hash": """
                ALTER TABLE users
                ADD COLUMN otp_hash VARCHAR(255)
            """,

            "otp_expires_at": """
                ALTER TABLE users
                ADD COLUMN otp_expires_at DATETIME
            """,

            # New OTP security fields
            "otp_attempts": """
                ALTER TABLE users
                ADD COLUMN otp_attempts INTEGER NOT NULL DEFAULT 0
            """,

            "otp_last_sent_at": """
                ALTER TABLE users
                ADD COLUMN otp_last_sent_at DATETIME
            """,

            "otp_locked_until": """
                ALTER TABLE users
                ADD COLUMN otp_locked_until DATETIME
            """
        }

        for column_name, migration_sql in migrations.items():

            if column_name not in existing_columns:

                connection.execute(text(migration_sql))

                print(f"Added database column: {column_name}")

            else:

                print(f"Column already exists: {column_name}")

    print("ChatSphere database migration completed successfully!")


if __name__ == "__main__":
    update_database()

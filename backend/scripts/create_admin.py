"""Create or update a TradeOS administrator account."""

from __future__ import annotations

import argparse

from sqlalchemy import text

from app.core.database import SessionLocal
from app.core.team_auth import password_hash


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--username", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--display-name", default="管理员")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        existing = db.execute(
            text("SELECT TOP 1 id FROM trade_app_users WHERE username = :username "),
            {"username": args.username},
        ).scalar()

        values = {
            "username": args.username,
            "display_name": args.display_name,
            "password_hash": password_hash(args.password),
        }

        if existing:
            db.execute(
                text(
                    """
                    UPDATE trade_app_users
                    SET display_name = :display_name,
                        password_hash = :password_hash,
                        role = 'admin',
                        status = 'active'
                    WHERE username = :username
                    """
                ),
                values,
            )
            action = "updated"
        else:
            db.execute(
                text(
                    """
                    INSERT INTO trade_app_users
                    (username, display_name, password_hash, role, status)
                    VALUES
                    (:username, :display_name, :password_hash, 'admin', 'active')
                    """
                ),
                values,
            )
            action = "created"

        db.commit()
        print(f"Administrator {action}: {args.username}")
    finally:
        db.close()


if __name__ == "__main__":
    main()

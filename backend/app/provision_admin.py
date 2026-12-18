"""Promote a verified account from a trusted deployment shell only."""

import argparse

from sqlalchemy import delete, select

from app.db.session import SessionLocal
from app.models.operations import LoginSession
from app.models.user import User


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument("--subject", required=True)
    args = parser.parse_args()
    with SessionLocal.begin() as db:
        user = db.scalar(
            select(User)
            .where(
                User.email == args.email.strip().lower(),
                User.google_sub == args.subject,
            )
            .with_for_update()
        )
        if not user:
            raise SystemExit("No matching Google account. Verify both identifiers.")
        user.role = "ADMIN"
        db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    print("Admin provisioned. Sign in again.")


if __name__ == "__main__":
    main()

from argparse import ArgumentParser
from getpass import getpass

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import password_hasher
from app.database import get_engine
from app.models import User
from app.schemas import Register


def main() -> None:
    parser = ArgumentParser(description="Create an administrator or staff account.")
    parser.add_argument("role", choices=["admin", "staff"])
    parser.add_argument("email")
    parser.add_argument("name")
    args = parser.parse_args()
    try:
        password = getpass("New password: ")
        confirmation = getpass("Confirm password: ")
    except (KeyboardInterrupt, EOFError):
        parser.exit(1, "\nAccount creation cancelled. Run the command again to retry.\n")
    if password != confirmation:
        parser.exit(1, "Passwords do not match.\n")
    try:
        payload = Register(email=args.email, full_name=args.name, password=password)
    except ValueError:
        parser.exit(1, "Enter a valid email and name and a password of 8 to 128 characters.\n")
    with Session(get_engine()) as session:
        session.add(User(
            role=args.role, email=payload.email.lower(), full_name=payload.full_name,
            password_hash=password_hasher.hash(payload.password),
        ))
        try:
            session.commit()
        except IntegrityError as error:
            if getattr(error.orig, "sqlstate", None) == "23505":
                parser.exit(1, "That email already has an account. Choose a different email.\n")
            raise
    print(f"Created {args.role} account.")


if __name__ == "__main__":
    main()

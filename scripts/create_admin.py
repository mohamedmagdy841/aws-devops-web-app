#!/usr/bin/env python3
"""
CLI Script to create an Admin User in AWS RDS PostgreSQL using Argon2 password hashing.
Usage:
    python -m scripts.create_admin
    or
    python scripts/create_admin.py --username admin --email admin@example.com --password adminpassword
"""

import argparse
import asyncio
import getpass
import sys
from pathlib import Path

# Add project root directory to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select

from app.database import AsyncSessionLocal, Base, engine
from app.models import User
from app.security import hash_password


async def create_admin(username: str, email: str, password: str) -> None:
    # Ensure database tables exist
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as session:
        # Check if username or email already exists
        stmt = select(User).where((User.username == username) | (User.email == email))
        result = await session.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing:
            print(f"[!] User with username '{existing.username}' or email '{existing.email}' already exists.")
            update = input("Do you want to update their password and grant admin privileges? (y/N): ").strip().lower()
            if update == 'y':
                existing.hashed_password = hash_password(password)
                existing.is_admin = True
                await session.commit()
                print(f"[✓] Admin user '{username}' successfully updated.")
            else:
                print("[-] Aborted.")
            return

        # Hash with Argon2
        print("[*] Hashing password with Argon2id...")
        hashed = hash_password(password)

        admin_user = User(
            username=username,
            email=email,
            hashed_password=hashed,
            is_admin=True,
        )

        session.add(admin_user)
        await session.commit()
        print(f"[✓] Admin user '{username}' ({email}) created successfully in the database!")


def parse_args():
    parser = argparse.ArgumentParser(description="Create an admin user for the FastAPI application.")
    parser.add_argument("--username", "-u", help="Admin username")
    parser.add_argument("--email", "-e", help="Admin email address")
    parser.add_argument("--password", "-p", help="Admin password")
    return parser.parse_args()


async def main():
    args = parse_args()

    username = args.username
    email = args.email
    password = args.password

    print("========================================")
    print("      FastAPI AWS Cloud Demo            ")
    print("        Create Admin User               ")
    print("========================================")

    if not username:
        username = input("Enter admin username [default: admin]: ").strip() or "admin"

    if not email:
        email = input("Enter admin email [default: admin@example.com]: ").strip() or "admin@example.com"

    if not password:
        password = getpass.getpass("Enter admin password: ").strip()
        confirm = getpass.getpass("Confirm password: ").strip()
        if password != confirm:
            print("[!] Error: Passwords do not match.")
            sys.exit(1)

    if not password:
        print("[!] Error: Password cannot be empty.")
        sys.exit(1)

    try:
        await create_admin(username, email, password)
    except Exception as e:
        print(f"[!] Failed to create admin: {e}")
        sys.exit(1)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())



import os
import secrets
from datetime import datetime, timezone
from typing import Literal

import psycopg
from psycopg.rows import dict_row

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, EmailStr, Field


# Environment variables
DATABASE_URL = os.getenv("DATABASE_URL", "")
ADMIN_USER = os.getenv("ADMIN_USER", "")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")


app = FastAPI()
security = HTTPBasic()


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
)


# Database connection
def get_db():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not configured")

    return psycopg.connect(
        DATABASE_URL,
        row_factory=dict_row
    )


# Create database table
@app.on_event("startup")
def startup():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL environment variable is missing")

    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                date TEXT NOT NULL,
                name VARCHAR(100) NOT NULL,
                email TEXT NOT NULL,
                plan TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'new',
                message TEXT NOT NULL
            )
        """)


# Admin authentication
def check_admin(
    credentials: HTTPBasicCredentials = Depends(security)
):
    ok_user = bool(ADMIN_USER) and secrets.compare_digest(
        credentials.username, ADMIN_USER
    )

    ok_pass = bool(ADMIN_PASSWORD) and secrets.compare_digest(
        credentials.password, ADMIN_PASSWORD
    )

    if not (ok_user and ok_pass):
        raise HTTPException(
            status_code=401,
            detail="Wrong login",
            headers={"WWW-Authenticate": "Basic"}
        )


# Request models
class Message(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr

    plan: Literal[
        "Question",
        "Hourly Services",
        "Website Projects",
        "Backend Development",
        "Mobile Applications",
        "Website Maintenance"
    ] = "Question"

    message: str = Field(min_length=1, max_length=5000)


class StatusUpdate(BaseModel):
    status: Literal["new", "in progress", "done"]


# Receive a new message
@app.post("/api/messages")
def receive_message(m: Message):
    message_id = secrets.token_hex(8)

    date = datetime.now(timezone.utc).strftime(
        "%Y-%m-%d %H:%M"
    )

    try:
        with get_db() as conn:
            conn.execute(
                """
                INSERT INTO messages
                (id, date, name, email, plan, status, message)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    message_id,
                    date,
                    m.name,
                    str(m.email),
                    m.plan,
                    "new",
                    m.message
                )
            )

    except Exception as e:
        print("Database error:", str(e))
        raise HTTPException(
            status_code=500,
            detail="Could not save message"
        )

    print("New message from:", m.name)

    return {"ok": True}


# Get all messages (Admin only)
@app.get(
    "/api/messages",
    dependencies=[Depends(check_admin)]
)
def list_messages():
    with get_db() as conn:
        messages = conn.execute(
            """
            SELECT * FROM messages
            ORDER BY date DESC
            """
        ).fetchall()

    return messages


# Update message status (Admin only)
@app.patch(
    "/api/messages/{message_id}",
    dependencies=[Depends(check_admin)]
)
def update_status(
    message_id: str,
    u: StatusUpdate
):
    with get_db() as conn:
        updated = conn.execute(
            """
            UPDATE messages
            SET status = %s
            WHERE id = %s
            RETURNING *
            """,
            (u.status, message_id)
        ).fetchone()

    if not updated:
        raise HTTPException(
            status_code=404,
            detail="Not found"
        )

    return updated


# Delete a message (Admin only)
@app.delete(
    "/api/messages/{message_id}",
    dependencies=[Depends(check_admin)]
)
def delete_message(message_id: str):
    with get_db() as conn:
        deleted = conn.execute(
            """
            DELETE FROM messages
            WHERE id = %s
            RETURNING id
            """,
            (message_id,)
        ).fetchone()

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Not found"
        )

    return {"ok": True}


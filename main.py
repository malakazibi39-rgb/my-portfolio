import json
import secrets
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, EmailStr, Field

# ---- CHANGE THESE ----
ADMIN_USER = "admin"
ADMIN_PASSWORD = "change-this-password"
# ----------------------

FILE = Path(__file__).parent / "messages.json"

app = FastAPI()
security = HTTPBasic()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
)


def load():
    if FILE.exists():
        return json.loads(FILE.read_text(encoding="utf-8"))
    return []


def save(messages):
    FILE.write_text(json.dumps(messages, ensure_ascii=False, indent=2), encoding="utf-8")


def check_admin(credentials: HTTPBasicCredentials = Depends(security)):
    ok_user = secrets.compare_digest(credentials.username, ADMIN_USER)
    ok_pass = secrets.compare_digest(credentials.password, ADMIN_PASSWORD)
    if not (ok_user and ok_pass):
        raise HTTPException(status_code=401, detail="Wrong login")


class Message(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    plan: Literal["Question", "Hourly Services", "Website Projects", "Backend Development", "Mobile Applications", "Website Maintenance"] = "Question"
    message: str = Field(min_length=1, max_length=5000)


class StatusUpdate(BaseModel):
    status: Literal["new", "in progress", "done"]


@app.post("/api/messages")
def receive_message(m: Message):
    messages = load()
    messages.append({
        "id": secrets.token_hex(8),
        "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "name": m.name,
        "email": m.email,
        "plan": m.plan,
        "status": "new",
        "message": m.message,
    })
    save(messages)
    print("New", m.plan, "from", m.name, m.email)
    return {"ok": True}


@app.get("/api/messages", dependencies=[Depends(check_admin)])
def list_messages():
    return list(reversed(load()))  # newest first


@app.patch("/api/messages/{message_id}", dependencies=[Depends(check_admin)])
def update_status(message_id: str, u: StatusUpdate):
    messages = load()
    for m in messages:
        if m["id"] == message_id:
            m["status"] = u.status
            save(messages)
            return m
    raise HTTPException(status_code=404, detail="Not found")


@app.delete("/api/messages/{message_id}", dependencies=[Depends(check_admin)])
def delete_message(message_id: str):
    save([m for m in load() if m["id"] != message_id])
    return {"ok": True}
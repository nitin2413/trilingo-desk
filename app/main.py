import hashlib
import json
import os
import secrets
import sqlite3
import time
from contextlib import asynccontextmanager, closing
from pathlib import Path
from typing import Annotated, Literal

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from .model import (
    ROOT,
    categories,
    classify,
    draft,
    languages,
    levels,
    route,
    samples,
    settings,
)

DB = Path(os.getenv("DESK_DATA", ROOT / "instance"))
hasher = PasswordHasher()
statuses = ["Open", "In progress", "Pending", "Resolved", "Closed"]
defaults = {
    "threshold": 60,
    "queues": ["Triage", "Security", "Technical", "Billing", "Account", "General"],
    "sla": dict(zip(levels, [15, 60, 240, 1440])),
    "rules": [
        {
            "category": c,
            "language": "*",
            "urgency": "*",
            "queue": "General" if c == "Other" else c,
            "enabled": True,
        }
        for c in categories
    ],
}


def connect():
    db = sqlite3.connect(DB / "desk.db", timeout=10, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("pragma foreign_keys=on")
    return db


def now():
    return int(time.time())


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def configuration(db):
    return json.loads(db.execute("select value from config").fetchone()[0])


def event(db, id, actor, kind, body, at=None):
    db.execute(
        "insert into messages(ticket,actor,kind,body,at) values(?,?,?,?,?)",
        (id, actor, kind, body, at or now()),
    )


def deadline(start, urgency, cfg, old=None):
    due = start + cfg["sla"][urgency] * 60
    return min(due, old) if old else due


def create(db, email, name, subject, body, source, at=None):
    cfg = configuration(db)
    pred = classify(subject, body)
    queue, reason = route(pred, cfg)
    token = secrets.token_urlsafe(32)
    at = at or now()
    id = db.execute(
        """insert into tickets(email,name,subject,source,token,created,due,language,script,category,urgency,prediction,queue,original,reason)
      values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            email,
            name,
            subject,
            source,
            digest(token),
            at,
            deadline(at, pred["urgency"], cfg),
            pred["language"],
            pred["script"],
            pred["category"],
            pred["urgency"],
            json.dumps(pred),
            queue,
            queue,
            reason,
        ),
    ).lastrowid
    event(db, id, name, "customer", body, at)
    return {"id": id, "token": token}


def init():
    DB.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(connect()) as db, db:
        db.executescript("""
        pragma journal_mode=WAL;
        create table if not exists users(name text primary key,hash text,role text,enabled integer default 1);
        create table if not exists sessions(token text primary key,user text references users(name),expires integer);
        create table if not exists config(value text);
        create table if not exists attempts(key text,at integer);
        create table if not exists tickets(id integer primary key,email text,name text,subject text,source text,token text unique,created integer,due integer,first integer,language text,script text,category text,urgency text,prediction text,queue text,original text,reason text,status text default 'Open',owner text default '',version integer default 1);
        create table if not exists messages(id integer primary key,ticket integer references tickets(id),actor text,kind text,body text,at integer);
        create index if not exists thread on messages(ticket,id);
        create table if not exists corrections(ticket integer references tickets(id),actor text,field text,before text,after text,at integer);
        """)
        db.execute("begin immediate")
        if db.execute("select 1 from config").fetchone():
            return
        db.execute("insert into config values(?)", (json.dumps(defaults),))
        credentials = DB / "first-login.txt"
        with credentials.open("w") as f:
            credentials.chmod(0o600)
            for name in ["admin", "agent"]:
                password = secrets.token_urlsafe(15)
                db.execute(
                    "insert into users(name,hash,role) values(?,?,?)",
                    (name, hasher.hash(password), name),
                )
                print(name, password, file=f)
        if os.getenv("DESK_SEED", "1") == "1":
            names = [
                "Aditi Roy",
                "Arjun Mehta",
                "Priya Das",
                "Rohan Sen",
                "Ananya Shah",
                "Dev Kumar",
                "Mira Bose",
                "Neha Gupta",
                "Kabir Ali",
                "Isha Patel",
                "Aman Singh",
                "Riya Ghosh",
                "Nisha Jain",
            ]
            for i, r in enumerate(samples):
                at = now() - (600 - i) * (8 if i >= 560 else 480)
                id = create(
                    db,
                    f"customer{i + 1}@example.com",
                    names[i % len(names)],
                    r["subject"],
                    r["body"],
                    "Sample",
                    at,
                )["id"]
                if i < 560:
                    t = dict(
                        db.execute("select * from tickets where id=?", (id,)).fetchone()
                    )
                    # Use the labelled category for historical sample responses.
                    t.update(category=r["category"], urgency=r["urgency"])
                    first = at + 60 * (2 + i % 71)
                    event(
                        db,
                        id,
                        "agent",
                        "reply",
                        draft(t, [r["body"]], local=True)["text"],
                        first,
                    )
                    db.execute(
                        "update tickets set first=?,status=?,owner='agent' where id=?",
                        (first, "Resolved" if i < 540 else "Pending", id),
                    )
                elif i % 4 == 0:
                    db.execute(
                        "update tickets set status='In progress',owner='agent' where id=?",
                        (id,),
                    )
        print("Initial passwords saved in", credentials, flush=True)


@asynccontextmanager
async def lifespan(app):
    init()
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=ROOT / "app/static"), name="static")


@app.middleware("http")
async def protect(req: Request, call_next):
    if req.method == "POST":
        if (
            req.headers.get("x-desk") != "1"
            or req.headers.get("content-type", "").split(";")[0] != "application/json"
        ):
            return JSONResponse({"detail": "Use the desk form or JSON client."}, 403)
        if (
            not req.headers.get("content-length", "").isdigit()
            or int(req.headers["content-length"]) > 100000
        ):
            return JSONResponse({"detail": "Request exceeds 100 KB."}, 413)
    res = await call_next(req)
    res.headers.update(
        {
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        }
    )
    return res


@app.get("/")
def home():
    return FileResponse(ROOT / "app/static/index.html")


@app.get("/health")
def health():
    with closing(connect()) as db:
        configuration(db)
    return {
        "status": "ok",
        "version": "1.0.0",
        "drafts": "API with local fallback"
        if settings["endpoint"]
        else "Local retrieval",
    }


def database():
    with closing(connect()) as db, db:
        yield db


Db = Annotated[sqlite3.Connection, Depends(database)]


def limit(req, db, kind, n):
    key = kind + req.client.host
    db.execute("delete from attempts where at<?", (now() - 600,))
    count = db.execute("select count(*) from attempts where key=?", (key,)).fetchone()[
        0
    ]
    if count >= n:
        raise HTTPException(429, "Too many attempts. Try again in ten minutes.")
    db.execute("insert into attempts values(?,?)", (key, now()))
    db.commit()


def staff(req: Request, db: Db):
    row = db.execute(
        "select name,role from sessions join users on name=user where token=? and expires>? and enabled=1",
        (digest(req.cookies.get("desk", "")), now()),
    ).fetchone()
    if not row:
        raise HTTPException(401, "Sign in to continue.")
    return dict(row)


Staff = Annotated[dict, Depends(staff)]


def admin(user: Staff):
    if user["role"] != "admin":
        raise HTTPException(403, "Administrator access required.")


Admin = Annotated[None, Depends(admin)]

Short = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
]
Body = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)
]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Login(Input):
    name: Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_.-]{2,32}$")]
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class User(Login):
    role: Literal["admin", "agent"]
    enabled: bool
    password: Annotated[str, StringConstraints(max_length=128)] = ""


@app.post("/api/login")
def login(data: Login, req: Request, res: Response, db: Db):
    limit(req, db, "login", 20)
    user = db.execute(
        "select * from users where name=? and enabled=1", (data.name,)
    ).fetchone()
    try:
        if not user:
            raise VerifyMismatchError()
        hasher.verify(user["hash"], data.password)
    except VerifyMismatchError:
        raise HTTPException(401, "Check your username and password.")
    token = secrets.token_urlsafe(32)
    db.execute("delete from sessions where expires<=?", (now(),))
    db.execute(
        "insert into sessions values(?,?,?)", (digest(token), data.name, now() + 43200)
    )
    res.set_cookie(
        "desk",
        token,
        httponly=True,
        samesite="strict",
        secure=req.url.scheme == "https",
        max_age=43200,
    )
    return {"name": data.name, "role": user["role"]}


@app.post("/api/logout")
def logout(req: Request, res: Response, db: Db):
    db.execute(
        "delete from sessions where token=?", (digest(req.cookies.get("desk", "")),)
    )
    res.delete_cookie("desk")


@app.post("/api/users")
def users(data: User, db: Db, user: Staff, check: Admin):
    if data.name == user["name"] and (not data.enabled or data.role != "admin"):
        raise HTTPException(400, "Keep your own administrator account active.")
    if data.name == "Unassigned":
        raise HTTPException(400, "Choose a different username.")
    old = db.execute("select hash from users where name=?", (data.name,)).fetchone()
    if (not old or data.password) and len(data.password) < 12:
        raise HTTPException(400, "Use at least 12 characters.")
    hashed = hasher.hash(data.password) if data.password else old["hash"]
    db.execute(
        "insert into users values(?,?,?,?) on conflict(name) do update set hash=excluded.hash,role=excluded.role,enabled=excluded.enabled",
        (data.name, hashed, data.role, data.enabled),
    )
    db.execute("delete from sessions where user=?", (data.name,))
    if not data.enabled:
        db.execute(
            "update tickets set owner='',version=version+1 where owner=?", (data.name,)
        )
    event(db, None, user["name"], "admin", "Changed account " + data.name)


class Mail(Input):
    sender: EmailStr = Field(alias="from")
    subject: Short
    body: Body
    name: Short = "Customer"


@app.post("/api/submit")
def submit(data: Mail, req: Request, db: Db):
    limit(req, db, "submit", 10)
    return create(db, data.sender, data.name, data.subject, data.body, "Web")


@app.post("/api/import")
def ingest(data: Mail, user: Staff, db: Db):
    return create(db, data.sender, data.name, data.subject, data.body, "Import")


class Track(Input):
    token: Short


class Follow(Track):
    body: Body


def tracked(db, token):
    row = db.execute(
        "select id,subject,status from tickets where token=?", (digest(token),)
    ).fetchone()
    if not row:
        raise HTTPException(404, "Check your private tracking link.")
    return dict(row)


@app.post("/api/track")
def track(data: Track, db: Db):
    t = tracked(db, data.token)
    t["messages"] = [
        dict(m)
        for m in db.execute(
            "select kind,body,at from messages where ticket=? and kind in ('customer','reply') order by id",
            (t["id"],),
        )
    ]
    return t


@app.post("/api/follow")
def follow(data: Follow, req: Request, db: Db):
    limit(req, db, "follow", 20)
    db.execute("begin immediate")
    t = tracked(db, data.token)
    event(db, t["id"], "Customer", "customer", data.body)
    if classify("", data.body)["incident"]:
        current = db.execute(
            "select queue,created,due,first from tickets where id=?", (t["id"],)
        ).fetchone()
        due = current["due"]
        if current["first"] is None:
            due = deadline(current["created"], "Critical", configuration(db), due)
        db.execute(
            "update tickets set queue='Security',category='Security',urgency='Critical',due=? where id=?",
            (due, t["id"]),
        )
        event(
            db,
            t["id"],
            "System",
            "history",
            f"Security escalation · {current['queue']} → Security · Critical",
        )
    if t["status"] != "Open":
        event(db, t["id"], "Customer", "history", t["status"] + " → Open")
    db.execute(
        "update tickets set status='Open',version=version+1 where id=?", (t["id"],)
    )


@app.get("/api/inbox")
def inbox(db: Db, user: Staff):
    tickets = [
        dict(r)
        for r in db.execute(
            "select id,subject,name,email,source,created,due,first,status,owner,queue,language,script,urgency,category from tickets order by id desc"
        )
    ]
    return {
        "user": user,
        "tickets": tickets,
        "config": configuration(db),
        "users": [
            dict(r)
            for r in db.execute("select name,role,enabled from users")
            if r["enabled"] or user["role"] == "admin"
        ],
        "statuses": statuses,
        "categories": categories,
        "levels": levels,
        "languages": languages,
    }


def get(db, id):
    row = db.execute("select * from tickets where id=?", (id,)).fetchone()
    if not row:
        raise HTTPException(404, "Ticket not found.")
    t = dict(row)
    del t["token"]
    t["prediction"] = json.loads(t["prediction"])
    t["messages"] = [
        dict(r)
        for r in db.execute("select * from messages where ticket=? order by id", (id,))
    ]
    return t


@app.get("/api/ticket/{id}")
def detail(id: int, db: Db, user: Staff):
    return get(db, id)


@app.post("/api/ticket/{id}/draft")
def suggest(id: int, db: Db, user: Staff):
    t = get(db, id)
    return draft(
        t,
        [
            m["kind"] + ": " + m["body"]
            for m in t["messages"]
            if m["kind"] in ("customer", "reply")
        ],
    )


class Change(Input):
    version: int
    kind: Literal["note", "reply", "update"]
    body: Body | None = None
    changes: dict[str, Short] = Field(default_factory=dict)


@app.post("/api/ticket/{id}")
def update(id: int, data: Change, user: Staff, db: Db):
    db.execute("begin immediate")
    t = get(db, id)
    if data.version != t["version"]:
        raise HTTPException(
            409, "This ticket changed. Copy any unsent text and refresh before saving."
        )
    choices = {
        "status": statuses,
        "category": categories,
        "urgency": levels,
        "language": languages,
        "script": ["Devanagari", "Latin", "Bengali", "Mixed"],
        "queue": configuration(db)["queues"],
        "owner": ["Unassigned"]
        + [r[0] for r in db.execute("select name from users where enabled=1")],
    }
    actor = user["name"]
    if data.kind != "update":
        if not data.body:
            raise HTTPException(400, "Enter a message.")
        event(db, id, actor, data.kind, data.body)
        if data.kind == "reply":
            db.execute(
                "update tickets set first=coalesce(first,?) where id=?", (now(), id)
            )
    else:
        for field, value in data.changes.items():
            if value not in choices.get(field, []):
                raise HTTPException(400, "Invalid ticket field or value.")
            if field == "owner" and value == "Unassigned":
                value = ""
            if value == t[field]:
                continue
            if field not in ("owner", "status"):
                db.execute(
                    "insert into corrections values(?,?,?,?,?,?)",
                    (id, actor, field, t[field], value, now()),
                )
            event(
                db,
                id,
                actor,
                "history",
                f"{field.title()} · {t[field] or 'Unassigned'} → {value or 'Unassigned'}",
            )
            db.execute(f"update tickets set {field}=? where id=?", (value, id))
            if field == "urgency" and not t["first"]:
                db.execute(
                    "update tickets set due=? where id=?",
                    (deadline(t["created"], value, configuration(db), t["due"]), id),
                )
    db.execute("update tickets set version=version+1 where id=?", (id,))
    return get(db, id)


class Rule(Input):
    category: Short
    urgency: Short
    language: Short
    queue: Short
    enabled: bool


class Config(Input):
    threshold: int = Field(ge=0, le=100)
    queues: list[
        Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9 -]{0,29}$")]
    ] = Field(max_length=40)
    sla: dict[str, Annotated[int, Field(ge=1, le=43200)]]
    rules: list[Rule] = Field(max_length=100)


@app.post("/api/config")
def configure(data: Config, db: Db, user: Staff, check: Admin):
    db.execute("begin immediate")
    if (
        not set(configuration(db)["queues"]) <= set(data.queues)
        or len(set(data.queues)) != len(data.queues)
        or set(data.sla) != set(levels)
    ):
        raise HTTPException(
            400, "Keep existing queues, unique names and all four deadlines."
        )
    for r in data.rules:
        if (
            r.queue not in data.queues
            or r.language not in languages + ["*"]
            or r.category not in categories + ["*"]
            or r.urgency not in levels + ["*"]
        ):
            raise HTTPException(400, "Invalid rule.")
    db.execute("update config set value=?", (data.model_dump_json(),))
    event(db, None, user["name"], "admin", "Updated routing and SLA settings")


@app.get("/api/reports")
def reports(db: Db, check: Admin):
    return [
        dict(r)
        for r in db.execute(
            "select * from corrections where field='queue' order by rowid desc"
        )
    ]

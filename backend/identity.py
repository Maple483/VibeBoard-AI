from contextvars import ContextVar
from hashlib import sha256
from secrets import token_urlsafe

from fastapi import Request
from starlette.concurrency import run_in_threadpool

from .database import DEMO_USER, database

COOKIE = "vibeboard_local_profile"
_current_user = ContextVar("vibeboard_user", default=DEMO_USER)


def current_user_id():
    return _current_user.get()


def resolve_profile(cookie):
    with database() as db:
        if cookie and len(cookie) == 43 and cookie.isascii():
            digest = sha256(cookie.encode()).hexdigest()
            known = db.execute("SELECT user_id FROM browser_profiles WHERE token_hash = ?", (digest,)).fetchone()
            if known:
                return known["user_id"], None

        # SQLite serializes first claims even when two browsers arrive at once.
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM browser_profiles").fetchone() is None:
            user_id = DEMO_USER
        else:
            user_id = db.execute("INSERT INTO users (name) VALUES ('Local viewer')").lastrowid
            db.execute("UPDATE users SET name = ? WHERE id = ?", (f"Local viewer {user_id}", user_id))
        token = token_urlsafe(32)
        db.execute("INSERT INTO browser_profiles VALUES (?, ?)", (user_id, sha256(token.encode()).hexdigest()))
    return user_id, token


async def identify_local_profile(request: Request, call_next):
    path = request.url.path
    if not path.startswith("/api/") or path.startswith("/api/community/media/"):
        return await call_next(request)

    user_id, issued = await run_in_threadpool(resolve_profile, request.cookies.get(COOKIE))
    context = _current_user.set(user_id)
    try:
        response = await call_next(request)
    finally:
        _current_user.reset(context)
    if issued:
        response.set_cookie(COOKIE, issued, max_age=365 * 24 * 60 * 60,
                            httponly=True, samesite="strict", secure=request.url.scheme == "https",
                            path="/api")
    response.headers["Cache-Control"] = "no-store"
    return response

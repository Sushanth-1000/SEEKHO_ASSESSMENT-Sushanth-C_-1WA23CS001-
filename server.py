"""Galti Pakdo - web server.

Run:  python server.py   then open http://localhost:8000
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import llm, tutor

ROOT = Path(__file__).parent
SAMPLES = ROOT / "samples"
LANGUAGES = ["English", "Hindi", "Kannada"]
MAX_UPLOAD = 8 * 1024 * 1024

app = FastAPI(title="Galti Pakdo")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
SESSIONS: dict[str, tutor.Session] = {}
LOCKS: dict[str, threading.Lock] = {}


def _get(sid: str) -> tutor.Session:
    s = SESSIONS.get(sid)
    if not s:
        raise HTTPException(404, "Session expired - upload the photo again.")
    return s


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/api/status")
def status():
    return {"llm": llm.available(), "model": llm.MODEL if llm.available() else None, "languages": LANGUAGES}


@app.get("/api/samples")
def samples():
    out = []
    for f in sorted(SAMPLES.glob("*.json")):
        meta = json.loads(f.read_text(encoding="utf-8"))
        out.append({"id": f.stem, "title": meta.get("title", f.stem), "image": f"/static/samples/{f.stem}.png"})
    return out


@app.post("/api/analyze")
async def analyze(file: UploadFile | None = File(None), sample: str | None = Form(None),
                  language: str = Form("English"), live: bool = Form(False)):
    language = language if language in LANGUAGES else "English"
    if sample:
        path = SAMPLES / f"{Path(sample).name}.json"
        if not path.exists():
            raise HTTPException(404, "Unknown sample")
        reading = None
        if llm.available() and live:
            # Read the sample photo for real; fall back to the saved transcription if the API is busy.
            try:
                img = (ROOT / "static" / "samples" / f"{path.stem}.png").read_bytes()
                reading = llm.read_notebook(img, "image/png")
            except Exception:  # noqa: BLE001
                reading = None
        if not reading or not reading.get("lines"):
            reading = json.loads(path.read_text(encoding="utf-8"))["reading"]
    elif file is not None:
        if not llm.available():
            raise HTTPException(400, "Reading a new photo needs a free Gemini API key in .env "
                                     "(see README). The two sample notebooks work without one.")
        data = await file.read()
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, "Photo is too large (max 8 MB).")
        try:
            reading = llm.read_notebook(data, file.content_type or "image/jpeg")
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, f"Couldn't read the photo: {e}") from e
        if not reading.get("lines"):
            raise HTTPException(422, "I couldn't find any handwritten working in that photo. "
                                     "Try a clearer, well-lit picture of the page.")
    else:
        raise HTTPException(400, "Send a photo or pick a sample.")
    s, view = tutor.start(reading, language)
    SESSIONS[s.id] = s
    return view


class Tap(BaseModel):
    session: str
    line: int


class Msg(BaseModel):
    session: str
    text: str


class Lang(BaseModel):
    session: str
    language: str


def _locked(sid: str, fn, *args):
    # One student, one conversation: requests for the same session run one at a time.
    s = _get(sid)
    with LOCKS.setdefault(sid, threading.Lock()):
        return fn(s, *args)


@app.post("/api/tap")
def tap(body: Tap):
    return _locked(body.session, tutor.tap, body.line)


@app.post("/api/message")
def message(body: Msg):
    return _locked(body.session, tutor.message, body.text[:500])


@app.post("/api/show")
def show(body: Msg):
    return _locked(body.session, tutor.show_me)


@app.post("/api/language")
def language(body: Lang):
    s = _get(body.session)
    if body.language in LANGUAGES:
        s.language = body.language
    return tutor.view(s)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.getenv("PORT", "8000")))

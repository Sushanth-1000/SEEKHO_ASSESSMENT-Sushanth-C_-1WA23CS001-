"""Thin wrapper around any OpenAI-compatible chat API (Gemini by default).

The model is used for two jobs only:
  1. reading the photo (transcribe the question and each line as written), and
  2. phrasing the tutor's replies naturally / in the student's language.
It is never asked to decide on its own whether a line is right - SymPy does that
when the maths can be parsed (see checker.py).
"""

from __future__ import annotations

import base64
import json
import os
import re

from dotenv import load_dotenv

load_dotenv()

BASE_URL = os.getenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
MODEL = os.getenv("LLM_MODEL", "gemini-flash-latest")
API_KEY = os.getenv("LLM_API_KEY") or os.getenv("GEMINI_API_KEY") or ""

_client = None


def available() -> bool:
    return bool(API_KEY)


def client():
    global _client
    if _client is None:
        from openai import OpenAI
        _client = OpenAI(api_key=API_KEY, base_url=BASE_URL, timeout=90)
    return _client


def _extract_json(text: str) -> dict:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start:end + 1])


READ_PROMPT = """You are reading a photo of a Class 10 (CBSE/State board, India) student's maths notebook.
The page has a question and the student's handwritten attempt.

Return ONLY a JSON object, no prose:
{
  "question": "the question as written, in words",
  "question_math": "the equation to solve in plain ASCII (e.g. 2x^2 - 7x + 3 = 0), or null if it is not a single equation",
  "variable": "x",
  "lines": ["each line of the student's working, top to bottom, in plain ASCII maths"],
  "first_wrong_guess": 3,
  "teacher_note": {
     "what_went_wrong": "one sentence, for the tutor only",
     "misconception": "short tag, e.g. 'sign when removing brackets'",
     "correct_line": "what that one line should have been"
  }
}

Rules:
- Copy the student's lines EXACTLY as written, including their mistakes. Never fix them.
- One array item per written line. Skip crossed-out lines and doodles.
- Use ^ for powers, * only if needed, / for fractions, sqrt() for roots.
- first_wrong_guess is the 1-based number of the FIRST line where the reasoning breaks
  (not a later line that only carries the earlier mistake forward); null if all correct.
"""


def read_notebook(image_bytes: bytes, mime: str = "image/jpeg") -> dict:
    b64 = base64.b64encode(image_bytes).decode()
    resp = client().chat.completions.create(
        model=MODEL,
        temperature=0,
        messages=[{
            "role": "user",
            "content": [
                {"type": "text", "text": READ_PROMPT},
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
            ],
        }],
    )
    data = _extract_json(resp.choices[0].message.content)
    data["lines"] = [str(l) for l in data.get("lines") or [] if str(l).strip()]
    return data


TUTOR_SYSTEM = """You are Seekho's maths tutor for a Class 10 student in India.
You speak like a kind, patient teacher sitting next to the student - short sentences, no lectures.
HARD RULES:
- Never give the final answer. Never write the corrected line for them.
- Never solve the question. Ask ONE question or give ONE nudge per reply.
- Keep replies under 60 words.
- Reply in {language}. If the language is Hindi or Kannada, write in that script but keep the maths in plain symbols.
"""


def tutor_reply(language: str, context: str, draft: str, student_said: str | None) -> str:
    """Rephrase the planned hint (draft) naturally, answering what the student said."""
    msgs = [
        {"role": "system", "content": TUTOR_SYSTEM.format(language=language)},
        {"role": "user", "content": (
            f"Situation (hidden from the student):\n{context}\n\n"
            f"Student just said: {student_said!r}\n\n"
            f"The hint you must give now (rephrase it in your own warm words, keep every number in it, "
            f"do not add more help than it contains):\n{draft}"
        )},
    ]
    resp = client().chat.completions.create(model=MODEL, temperature=0.4, messages=msgs)
    return resp.choices[0].message.content.strip()

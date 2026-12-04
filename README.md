# Galti Pakdo (गलती पकड़ो): catch your own slip

**Seekho AI Intern, Stage 1 Assignment** · Sushanth C · 1WA23CS001

> A Class 10 student uploads a photo of their maths attempt. Galti Pakdo finds the **exact line** where their thinking broke, then gets the **student** to find it, fix it and finish the question. It never prints the solution.

### ▶ [Watch the demo video (3 min 39 s)](https://drive.google.com/file/d/1n9Y5VgdtjPjZv4ENcljVCeto-XbeQOrE/view?usp=sharing)

| Student finds their own broken line | Hint ladder, when the student stays confused |
|---|---|
| ![Student taps the line they think is wrong](docs/find-the-line.png) | ![Hints get stronger one rung at a time](docs/hint-ladder.png) |

---

## Contents
- [The problem](#the-problem)
- [How it works](#how-it-works)
- [The two demo students](#the-two-demo-students)
- [Setup](#setup)
- [Project structure](#project-structure)
- [Design decisions](#design-decisions)
- [Limitations](#limitations)
- [Credits](#credits)

---

## The problem

When a student gets a question wrong, they rarely need the full answer. They need to see **where their own thinking broke**. Most AI tutors ignore the attempt and print a perfect solution, which the student copies and forgets.

A good teacher does something else: they put a finger on **one line** of the notebook and say, "Look here again." Galti Pakdo is built around that moment.

## How it works

```mermaid
flowchart LR
    A[Photo of question<br/>+ student's attempt] --> B[Gemini vision<br/>transcribes every line<br/>as written]
    B --> C[SymPy step checker<br/>finds the first line whose<br/>solutions change]
    C --> D[FIND<br/>student taps the<br/>line they suspect]
    D --> E[FIX<br/>student rewrites that line<br/>5-rung hint ladder]
    E --> F[FINISH<br/>student solves the rest,<br/>every step checked]
    F --> G[REFLECT<br/>mistake diary +<br/>teacher summary]
```

### 1. The AI reads, an algebra engine judges
The vision model (Gemini) has one job: transcribe the page, copying every line **exactly as written, mistakes included**. Deciding which line is wrong is done with **SymPy**, not the LLM:

> Every correct line of working must have the **same solution set** as the question. The **first** line whose solution set changes is where the thinking broke. Later lines that only carry the mistake forward are not blamed.

This check is exact, so the tutor cannot "hallucinate" a mistake. If SymPy can't read the working (word problems, geometry), the app uses the model's judgement instead and says so on screen.

### 2. FIND: the student finds the mistake first
The tutor doesn't point at the error. It asks the student to **tap the line they think is wrong**, and every answer teaches something:

| Student taps... | Tutor says |
|---|---|
| a line **above** the slip | "Line 1 is fine. It follows from the question. Look further down." |
| a line **below** the slip | "Good eye, line 4 is wrong, but it only **copied** an earlier mistake. Look higher up." |
| the right line | "Yes, line 2! Now rewrite it so it says the same thing as line 1." |

After two misses the search is narrowed. After three, the tutor points to the line.

### 3. FIX: a five-rung hint ladder
The student rewrites **only** the broken line. Each wrong try, "I don't understand", or **I'm stuck** climbs one rung, and each rung shows the mistake in a different way:

| Rung | Student gets | Example: `5x − 3(x − 4) = 20` written as `5x − 3x − 12 = 20` |
|---|---|---|
| 1 · Nudge | where to look | "What happens to the sign when you remove the brackets? Where does that happen in line 2?" |
| 2 · Number test | plug in a number, compare the two lines | "Try x = 1. Line 1: left 14, right 20. Line 2: left −10, right 20. Two equal lines would balance the same way." |
| 3 · Side by side | both lines expanded to `… = 0` | "Line 1 becomes 2x − 8 = 0, but line 2 becomes 2x − 32 = 0. Which term doesn't match?" |
| 4 · Fill the blank | the line with only the wrong piece hidden | `5x − 3x __ 12 = 20` |
| 5 · Show the line | **only** the corrected line, **never the final answer**, and the student must explain *why* | "Line 2 should be 5x − 3x + 12 = 20. Why is this right and yours wasn't?" |

The rung 2 and rung 3 hints are **computed by SymPy from the student's own working**. If the student types a different wrong line, the next hint tests *that* line.

### 4. FINISH: the student solves the rest
After the fix, the student carries on line by line, and each line is checked. A wrong answer gets a self-check, not the answer: *"Put x = 5 back into 2x = 8: the left side becomes 10, but the right side is 8."*

### 5. REFLECT: mistake diary and teacher flag
The student writes **one rule in their own words** (e.g. "minus times minus is plus"). A summary card shows where they slipped, the type of mistake, how they found it, how many hints and tries it took, and the time spent. Each session is labelled **Got it quickly** or **Needed more support**, and the second label flags the student for a teacher.

### 6. In the student's language, without leaking answers
The tutor can speak **English, Hindi or Kannada**, in line with Seekho's learn-in-your-language mission. Every model reply passes an **answer-leak guard**: if it contains the final answer, or the corrected line before rung 5, it is discarded and the plain hint is used instead.

## The two demo students

| | **Riya**: gets it quickly | **Arjun**: stays confused |
|---|---|---|
| Question | Solve `2x² − 7x + 3 = 0` by factorisation | Solve `5x − 3(x − 4) = 20` |
| The slip | line 3: `−1(x + 3)` instead of `−1(x − 3)` | line 2: `−3 × −4` written as `−12` |
| Finding it | taps line 3 straight away | taps 4 and 3 (both only carried the mistake), then 1, and the tutor points to line 2 |
| Fixing it | right on the first try, **0 hints** | wrong rewrite, "I don't understand", "why??", stuck: **all 5 rungs** |
| Finishing | solves the rest alone | writes `x = 5`, the plug-back check catches it, then gets `x = 4` |
| Summary | **Got it quickly** | **Needed more support**, flagged for the teacher |

**Video timeline:** 0:00 intro · 0:28 how it works · 0:49 Riya · 1:30 Arjun · 3:09 Hindi · 3:17 summary

Both journeys are also automated tests in [`tests/test_app.py`](tests/test_app.py).

## Setup

**Needs:** Python 3.10+ and a free Gemini API key ([get one here](https://aistudio.google.com/apikey)).

```bash
git clone https://github.com/Sushanth-1000/SEEKHO_ASSESSMENT-Sushanth-C_-1WA23CS001-.git
cd SEEKHO_ASSESSMENT-Sushanth-C_-1WA23CS001-

python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

copy .env.example .env            # macOS/Linux: cp .env.example .env
# open .env and paste your key:  GEMINI_API_KEY=...

python server.py
```

Open **http://localhost:8000**, then upload a notebook photo or click one of the two sample notebooks.

| | |
|---|---|
| **Without a key** | Both sample notebooks still work end to end, using their saved transcriptions in `samples/*.json`. Uploading a new photo needs a key. |
| **Other providers** | Any OpenAI-compatible vision API works. Set `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY` in `.env`. |
| **Tests** | `python -m pytest -q` runs 12 tests, offline, in about 3 s |
| **Secrets** | No API key is committed. `.env` is git-ignored. |

## Project structure

```
server.py              FastAPI app and API routes
app/
  checker.py           SymPy step checker: first broken line, number test, expansions, sign-slip detection
  tutor.py             FIND -> FIX -> FINISH -> REFLECT state machine, hint ladder, answer-leak guard
  llm.py               OpenAI-compatible client: read the photo, phrase/translate hints, model fallback
static/index.html      single-page UI (notebook + tutor chat), no build step
samples/               two demo notebook pages + make_samples.py that draws them
tests/                 checker, both student journeys, leak guard, API
docs/                  README screenshots
```

## Design decisions

| Decision | Why |
|---|---|
| **The LLM reads, SymPy judges** | LLMs are good at reading handwriting but unreliable at checking algebra. Exact solution sets make the verdict trustworthy and explainable. |
| **The student finds the line first** | Spotting your own mistake is the skill that transfers. The "carried a mistake" reply teaches the difference between making an error and copying it forward. |
| **Hints from different angles, not just louder** | A student who doesn't get the nudge may get the number test or the side-by-side view. Each rung adds one new way of seeing it. |
| **Never the final answer** | Even at the last rung only one line is shown, and the student must explain it and then finish the question themselves. |
| **The confused student is flagged, not abandoned** | The summary tells a teacher exactly which misconception to revisit. |
| **Model fallback chain** | Free-tier models get busy. The app tries `gemini-3.5-flash`, then `gemini-3.5-flash-lite`, `gemini-flash-lite-latest` and Gemma 4. |

## Limitations
- Exact checking covers **equations and expressions in one variable** (linear and quadratic), which is most Class 10 algebra. Trigonometry, AP word problems and geometry proofs fall back to the model's judgement, and the UI says so.
- Everything depends on the photo being transcribed correctly. The transcription is shown next to the photo so the student can spot a misread.
- Sessions are kept in memory, which is enough for a prototype. A real deployment would store them in a database.

## Credits
Designed and built by Sushanth C. AI coding assistants were used while developing, as the assignment allows.

Open-source libraries and services used:
- [FastAPI](https://fastapi.tiangolo.com/) and [Uvicorn](https://www.uvicorn.org/): web server
- [SymPy](https://www.sympy.org/): exact algebra for step checking
- [HTTPX](https://www.python-httpx.org/): calls Gemini's [OpenAI-compatible endpoint](https://ai.google.dev/gemini-api/docs/openai)
- [Pillow](https://python-pillow.org/): draws the sample notebook pages
- [python-dotenv](https://github.com/theskumar/python-dotenv), [pytest](https://pytest.org/)
- Google Gemini (free tier): handwriting reading and Hindi/Kannada phrasing
- Demo video: screen recorded with [Playwright](https://playwright.dev/) and narrated with an AI voice ([edge-tts](https://github.com/rany2/edge-tts))

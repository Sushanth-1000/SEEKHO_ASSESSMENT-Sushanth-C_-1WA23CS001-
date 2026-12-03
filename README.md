# Galti Pakdo (गलती पकड़ो): catch your own slip

**Seekho AI Intern, Stage 1** · Sushanth C · 1WA23CS001

A Class 10 student uploads a photo of a maths question and their attempt. Galti Pakdo reads the handwriting, works out **exactly which line** the thinking broke on, and then **makes the student find and fix it themselves**. It never prints the solution.

**Demo video (≤ 5 min):** `ADD YOUR LINK HERE` (YouTube unlisted or Google Drive, "anyone with the link")

---

## Setup

Needs Python 3.10+.

```bash
git clone https://github.com/Sushanth-1000/SEEKHO_ASSESSMENT-Sushanth-C_-1WA23CS001-.git
cd SEEKHO_ASSESSMENT-Sushanth-C_-1WA23CS001-
python -m venv .venv
# Windows:  .venv\Scripts\activate        macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env      # macOS/Linux: cp .env.example .env
# open .env and paste a free Gemini key from https://aistudio.google.com/apikey
python server.py
```

Open **http://localhost:8000**.

- **With a key:** upload any notebook photo. The model reads it, and SymPy checks it.
- **Without a key:** the two sample notebooks still work end to end, because their transcriptions are saved in `samples/*.json`. Uploading a new photo needs the key.
- Any OpenAI-compatible vision model can be used instead (Groq, OpenRouter, etc.). Set `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY` in `.env`.
- Tests: `python -m pytest -q`

No API key is committed. `.env` is git-ignored.

---

## Approach

### The problem with normal AI tutors
They read the question, ignore the student's attempt, and print a perfect solution. The student copies it and forgets it. A good teacher does the opposite: they put a finger on **one line** of the notebook and say, "Look here again."

### What Galti Pakdo does differently

**1. The AI reads, and the algebra engine judges.**
The vision model's only job is to transcribe the page: the question, then every line **exactly as written, mistakes included**. Deciding which line is wrong is done with **SymPy**, not the LLM:

> Every correct line of working must have the same solution set as the question. The **first** line whose solution set changes is where the thinking broke. Later lines that only carry that mistake forward are not blamed.

This is exact, so the tutor cannot "hallucinate" a mistake. When SymPy can't read the working (word problems, geometry), the app falls back to the model's own judgement and says so on screen.

**2. The student finds the mistake first.**
Before the tutor says anything, it asks the student to **tap the line they think is wrong**. The answer is always informative:
- tapping a line *above* the slip: "Line 1 is fine, look further down."
- tapping a line *below* it: "Good eye, line 4 is wrong, but it only **copied** an earlier mistake. Look higher up." This teaches the difference between making an error and carrying one forward.
- after two misses, the tutor narrows the search. After three, it points at the line.

**3. A five-rung hint ladder for fixing it.** The student rewrites only the broken line. Each wrong try, "I don't get it", or "I'm stuck" climbs one rung, and each rung uses a different way of seeing the problem:

| Rung | What the student gets | Example (`5x − 3(x − 4) = 20`, wrote `5x − 3x − 12 = 20`) |
|---|---|---|
| 1 Nudge | where to look | "Think about negative × negative when opening brackets. Where does that happen in line 2?" |
| 2 Number test | plug in a number and compare the lines | "Try x = 1. Line 1: left 14, right 20. Line 2: left −10, right 20. Equal lines would balance the same way." |
| 3 Side by side | both lines expanded to `… = 0` | "Line 1 becomes 2x − 8 = 0, line 2 becomes 2x − 32 = 0. Spot the term that doesn't match." |
| 4 Fill the blank | the line with only the wrong piece blanked | `5x − 3x __ 12 = 20` |
| 5 Show the line | **only** the corrected line, never the answer, and the student must explain *why* it is right | "Line 2 should be 5x − 3x + 12 = 20. Tell me in your own words why." |

The number test and side-by-side hints are **computed by SymPy from the student's own line**. If the student types a new wrong line, the next hint tests *that* line.

**4. The student finishes the problem themselves.** After the fix, they carry on line by line, and every line is checked. A wrong final answer gets a plug-it-back-in check ("Put x = 5 back into 2x = 8: left side 10, right side 8"), never the answer.

**5. Mistake diary and teacher flag.** At the end the student writes one rule in their own words ("minus × minus is plus"). A summary shows where they slipped, the type of mistake, how they found it, how many hints they used and how many tries it took to fix. It labels the session **"Got it quickly"** or **"Needed more support"**, and the second label flags the student for a teacher.

**6. Answer-leak guard.** When a key is set, the LLM rewords each hint naturally and can translate it into **Hindi or Kannada** (Seekho's learn-in-your-language idea). Each reply is checked: if it contains the final answer or the corrected line before rung 5, it is thrown away and the plain hint is used instead.

### The two demo students
| | Riya (gets it quickly) | Arjun (stays confused) |
|---|---|---|
| Question | Solve `2x² − 7x + 3 = 0` by factorisation | Solve `5x − 3(x − 4) = 20` |
| Slip | line 3: `−1(x + 3)` instead of `−1(x − 3)` | line 2: `−3 × −4` written as `−12` |
| Finding it | taps line 3 straight away | taps 4, then 3 (both "carried a mistake"), then 1, and the tutor points to line 2 |
| Fixing it | correct on the first try, no hints | wrong rewrite, "I don't get it", "why??", stuck: all 5 rungs |
| Finishing | finishes alone | gets `x = 5`, a plug-in check catches it, then `x = 4` |
| Summary | Got it quickly | Needed more support, flagged for the teacher |

Both journeys are automated in `tests/test_app.py`.

### Project layout
```
server.py            FastAPI app + routes
app/checker.py       SymPy step checker (first broken line, number test, expansions)
app/tutor.py         find -> fix -> finish -> reflect state machine, hint ladder, leak guard
app/llm.py           OpenAI-compatible client: read the photo, phrase/translate hints
static/index.html    single-page UI (notebook + tutor chat), no build step
samples/             two demo notebooks (+ make_samples.py that draws them)
tests/test_app.py    checker, both student journeys, leak guard, API
```

### Limits (honest)
- The automatic check covers **equations in one variable** (linear and quadratic), which is most Class 10 algebra. Other topics fall back to the model's judgement.
- The tutor needs the model to transcribe the handwriting correctly. If it misreads a line, the student can see the transcription next to their photo.
- Sessions are kept in memory, which is enough for a prototype.

---

## Credits
Built by me. AI coding assistants were used while writing code, as the brief allows. Open-source libraries used:
- [FastAPI](https://fastapi.tiangolo.com/) and [Uvicorn](https://www.uvicorn.org/): web server
- [SymPy](https://www.sympy.org/): exact algebra for checking steps
- [HTTPX](https://www.python-httpx.org/): calls Gemini through its OpenAI-compatible API
- [Pillow](https://python-pillow.org/): drawing the sample notebook pages
- [python-dotenv](https://github.com/theskumar/python-dotenv), [pytest](https://pytest.org/)
- Vision model: Google Gemini free tier (`gemini-3.5-flash`, falling back to `gemini-3.5-flash-lite`, `gemini-flash-lite-latest`, then Gemma 4 when a model is busy or out of quota) via its [OpenAI-compatible endpoint](https://ai.google.dev/gemini-api/docs/openai)

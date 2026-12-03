"""The tutoring conversation, as a small state machine.

Stage FIND   - the student hunts for their own broken line ("warmer / colder").
Stage FIX    - the student rewrites that one line. Wrong tries climb a hint ladder.
Stage FINISH - the student carries on from the fixed line to the answer.
Stage REFLECT- the student writes one rule in their own words ("mistake diary").

The final answer is never shown. Even at the last rung of the ladder the tutor
only reveals the single corrected line and asks the student to explain it back.
"""

from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass, field

from . import checker, llm

MAX_FIND_MISSES = 2          # after this the tutor narrows the search for them
LADDER = ["nudge", "number_test", "side_by_side", "fill_blank", "show_line"]


@dataclass
class Session:
    question: str
    question_math: str | None
    lines: list[str]
    var: str
    check: checker.CheckResult
    first_wrong: int | None
    note: dict
    language: str = "English"
    stage: str = "find"
    find_misses: int = 0
    taps: dict = field(default_factory=dict)      # wrong guesses: line -> above | below
    found_by: str = ""           # self | narrowed | shown
    hint_level: int = 0          # index into LADDER, -1 = none given yet
    fix_tries: int = 0
    finish_tries: int = 0
    work: list[str] = field(default_factory=list)   # lines the student wrote with the tutor
    diary: str = ""
    history: list[dict] = field(default_factory=list)
    started: float = field(default_factory=time.time)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    # ---------- helpers ----------
    def prev_label(self) -> str:
        n = self.check.evidence.get("prev_n")
        return f"line {n}" if n else "the question"

    def say(self, text: str, kind: str = "hint", student_said: str | None = None, draft_ctx: str = "") -> dict:
        text = self._phrase(text, student_said, draft_ctx)
        msg = {"role": "tutor", "text": text, "kind": kind}
        self.history.append(msg)
        return msg

    def _phrase(self, draft: str, student_said: str | None, ctx: str) -> str:
        """Let the LLM phrase the hint (and translate), but keep the draft if it leaks."""
        if not llm.available():
            return draft
        if self.language == "English" and not student_said:
            return draft
        context = (
            f"Question: {self.question}\nStudent's lines: {self.lines}\n"
            f"First wrong line: {self.first_wrong}\nStage: {self.stage}\n{ctx}"
        )
        try:
            out = llm.tutor_reply(self.language, context, draft, student_said)
        except Exception:  # noqa: BLE001 - network trouble should never break the lesson
            return draft
        return out if not self._leaks(out, draft) else draft

    def _leaks(self, text: str, draft: str) -> bool:
        """True if the reply gives away more than the planned hint did."""
        squash = lambda s: re.sub(r"\s+", "", s.lower())
        t = squash(text)
        for val in checker.answer_strings(self.check.reference):
            pat = rf"{re.escape(self.var)}=\-?{re.escape(val)}(?![\d/.])"
            if re.search(pat, t) and not re.search(pat, squash(draft)):
                return True
        cl = (self.note or {}).get("correct_line")
        if cl and squash(cl) in t and squash(cl) not in squash(draft):
            return True
        return False

    def summary(self) -> dict:
        quick = self.found_by == "self" and self.hint_level <= 1 and self.fix_tries <= 2
        return {
            "profile": "Got it quickly" if quick else "Needed more support",
            "broken_line": self.first_wrong,
            "misconception": (self.note or {}).get("misconception") or slip_name(self.check.evidence),
            "found_by": {"self": "found it on their own", "narrowed": "found it after the search was narrowed",
                         "shown": "line was pointed out"}.get(self.found_by, "-"),
            "wrong_taps": self.find_misses,
            "hints_used": max(self.hint_level, 0),
            "fix_tries": self.fix_tries,
            "minutes": round((time.time() - self.started) / 60, 1),
            "diary": self.diary,
            "teacher_flag": not quick,
        }


def slip_name(ev: dict) -> str:
    return {"sign": "sign slip", "one-term": "one term changed"}.get(ev.get("slip", ""), "step does not follow")


# ---------------------------------------------------------------- start

def start(reading: dict, language: str = "English") -> tuple[Session, dict]:
    lines = reading["lines"]
    res = checker.check_steps(reading.get("question_math"), lines, reading.get("variable"))
    first_wrong, method = res.first_wrong, res.method
    llm_guess = reading.get("first_wrong_guess")
    if first_wrong is None and llm_guess and any(l.status == "unchecked" for l in res.lines):
        # SymPy could not read some lines; fall back to the vision model's judgement.
        first_wrong, method = int(llm_guess), "llm"
    res.method = method if first_wrong else res.method
    s = Session(question=reading.get("question", ""), question_math=reading.get("question_math"), lines=lines, var=res.var, check=res,
                first_wrong=first_wrong, note=reading.get("teacher_note") or {}, language=language)
    if first_wrong is None:
        s.stage = "reflect"
        s.found_by = "self"
        s.say("I checked every line and they all follow from the question. Well done! "
              "Before you go: in one line, what helped you get this right?", "praise")
    else:
        n = len(lines)
        s.say(f"I've read your notebook: {n} lines of working. Most of it is good, but your thinking "
              f"slipped on ONE line. Before I say anything, be the teacher: tap the line you think went wrong.",
              "find")
    return s, view(s)


# ---------------------------------------------------------------- find stage

def tap(s: Session, n: int) -> dict:
    if s.stage != "find":
        return view(s)
    s.history.append({"role": "student", "text": f"I think it's line {n}.", "kind": "tap"})
    fw = s.first_wrong
    if n == fw:
        s.found_by = s.found_by or ("self" if s.find_misses == 0 else "narrowed")
        s.stage = "fix"
        s.say(f"Yes, line {n}! Everything above it is correct. Now, without looking anything up, rewrite "
              f"line {n} so that it says exactly the same thing as {s.prev_label()}. Type it below.", "found")
        return view(s)
    s.find_misses += 1
    s.taps[n] = "above" if n < fw else "below"
    if n < fw:
        above = "the question" if n == 1 else "the line above"
        msg = f"Line {n} is actually fine. It follows correctly from {above}. Look further down."
    else:
        msg = (f"Good eye, line {n} is wrong, but it only copied a mistake made earlier. "
               f"Something above line {n} broke first. Look higher up.")
    if s.find_misses >= MAX_FIND_MISSES + 1:
        s.found_by = "shown"
        s.stage = "fix"
        s.say(f"{msg} Let me help: it's line {fw}. Compare it with {s.prev_label()}. Rewrite line {fw} "
              f"so that it says the same thing as {s.prev_label()}.", "found")
    elif s.find_misses == MAX_FIND_MISSES:
        lo, hi = max(1, fw - 1), min(len(s.lines), fw + 1)
        s.say(f"{msg} Clue: the slip is somewhere between line {lo} and line {hi}.", "narrow")
    else:
        s.say(msg, "find")
    return view(s)


def show_me(s: Session) -> dict:
    if s.stage == "find":
        s.find_misses = max(s.find_misses, MAX_FIND_MISSES + 1)
        s.history.append({"role": "student", "text": "I can't find it.", "kind": "stuck"})
        s.found_by = "shown"
        s.stage = "fix"
        s.say(f"That's okay. It's line {s.first_wrong}. Put your finger on {s.prev_label()} and line "
              f"{s.first_wrong} side by side. Rewrite line {s.first_wrong} so it says the same thing.", "found")
        return view(s)
    return message(s, "I'm stuck")


# ---------------------------------------------------------------- fix / finish

def message(s: Session, text: str) -> dict:
    text = (text or "").strip()
    if not text:
        return view(s)
    s.history.append({"role": "student", "text": text, "kind": "chat"})

    if s.stage == "reflect":
        s.diary = text
        s.stage = "done"
        s.say("Saved to your mistake diary. Next time you reach a step like this, read your own rule first. "
              "See you in the next question!", "done")
        return view(s)
    if s.stage == "done":
        s.say("This question is finished. Upload another one whenever you're ready.", "done")
        return view(s)
    if s.stage == "find":
        m = re.search(r"\b(?:line\s*)?(\d+)\b", text, re.I)
        if m and 1 <= int(m.group(1)) <= len(s.lines):
            s.history.pop()
            return tap(s, int(m.group(1)))
        s.say("First, tap the line in your notebook that you think went wrong. Guessing is fine!", "find")
        return view(s)

    is_maths = checker.looks_like_maths(text, s.var)
    if not is_maths and "=" in text and re.search(r"\d", text):
        # Looks like an attempt at a line but didn't parse: don't spend a hint on a typo.
        s.history.append({"role": "tutor", "kind": "hint", "text":
                          "I couldn't read that line. Check the brackets and signs, then send it again. "
                          "(Example of a line I can read: 3(x - 2) = 2x + 1)"})
        return view(s)
    if not is_maths and s.stage == "finish":
        last = s.work[-1] if s.work else s.question_math
        s.say(f"Start from your last correct line: {last}. What ONE step brings {s.var} closer to being "
              f"alone? Undo the + or - first, then the multiplication. Write just that next line.",
              "hint", student_said=text)
        return view(s)
    if not is_maths and s.hint_level >= len(LADDER) and len(text) > 12 and "stuck" not in text.lower():
        # They were shown the line and asked to explain it: that explanation is the point.
        s.say(f"Good, putting it in your own words is how it sticks. Now type the corrected line "
              f"{s.first_wrong} yourself and carry on to the answer.", "ok", student_said=text)
        return view(s)
    if not is_maths:
        # "I don't get it", "why?", "idk" -> climb the ladder, answering what they said.
        return _next_hint(s, student_said=text)

    ok = _line_is_right(s, text)
    if s.stage == "fix":
        s.fix_tries += 1
        if ok:
            s.work.append(text)
            s.stage = "finish"
            if checker.is_final_answer(text, s.var):
                return _finished(s)
            s.say(f"That's it! Your new line {s.first_wrong} matches {s.prev_label()} exactly. "
                  f"Now carry on from here, one line at a time, until you find {s.var}.", "fixed")
            return view(s)
        return _next_hint(s, student_said=text, attempt=text)

    # finish stage
    s.finish_tries += 1
    if ok:
        s.work.append(text)
        if checker.is_final_answer(text, s.var):
            return _finished(s)
        s.say("Correct step. Keep going.", "ok")
        return view(s)
    last = s.work[-1] if s.work else (s.lines[s.first_wrong - 2] if s.first_wrong > 1 else s.question_math)
    if checker.is_final_answer(text, s.var):
        tip = _plug_back(text, last, s.var)
    else:
        ev = _compare(last, text, s.var) if last else {}
        tip = _number_test_text(ev, "your last correct line", "this new line", s.var) if ev.get("number_test") else ""
    s.say(f"Hmm, this step changes the answer, so something slipped again. {tip} "
          f"Check it the same way you checked line {s.first_wrong}.".strip(), "hint")
    return view(s)


def _finished(s: Session) -> dict:
    s.stage = "reflect"
    s.say(f"You did it, and you got there yourself. You fixed line {s.first_wrong} and finished the question. "
          "Last thing: write ONE short rule, in your own words, that would have stopped this slip. "
          "It goes in your mistake diary.", "praise")
    return view(s)


def _line_is_right(s: Session, text: str) -> bool:
    if s.check.reference is not None:
        return checker.same_as_reference(text, s.check.reference, s.var)
    # No machine-checkable reference (word problem etc.): compare with the tutor's note.
    cl = (s.note or {}).get("correct_line", "")
    squash = lambda t: re.sub(r"\s+", "", checker.normalise(t)).lower()
    return bool(cl) and squash(cl) == squash(text)


def _compare(prev_text: str, new_text: str, var: str) -> dict:
    r = checker.check_steps(prev_text, [new_text], var)
    return r.evidence


def _plug_back(answer: str, last: str | None, var: str) -> str:
    """'Put x = 5 back into 2x = 8' - the student checks their own answer."""
    import sympy as sp
    v = sp.Symbol(var, real=True)
    a, l = checker.parse_line(answer, v), checker.parse_line(last or "", v)
    if a.kind != "answer" or l.kind != "equation" or l.lhs is None:
        return ""
    parts = []
    for val in list(a.solutions)[:2]:
        L, R = l.lhs.subs(v, val), l.rhs.subs(v, val)
        if sp.simplify(L - R) != 0:
            parts.append(f"Put {var} = {val} back into {last}: the left side becomes {checker._pretty(L)}, "
                         f"but the right side is {checker._pretty(R)}.")
    return " ".join(parts)


def _number_test_text(ev: dict, a_name: str, b_name: str, var: str) -> str:
    nt = ev.get("number_test")
    if not nt:
        return ""
    v = nt["value"]
    (pl, pr), (bl, br) = nt["prev"], nt["bad"]
    return (f"Try {var} = {v}. In {a_name} the left side is {pl} and the right side is {pr}. "
            f"In {b_name} the left side is {bl} and the right side is {br}. "
            f"Two lines that say the same thing would balance the same way.")


def _next_hint(s: Session, student_said: str, attempt: str | None = None) -> dict:
    ev = s.check.evidence
    k, prev = s.first_wrong, s.prev_label()
    # If they typed a new (still wrong) line, test THEIR line, not the original one.
    if attempt:
        prev_text = s.lines[k - 2] if k > 1 else s.question_math
        ev2 = _compare(prev_text, attempt, s.var) if prev_text else {}
        if ev2.get("number_test"):
            ev = {**ev, **{kk: ev2[kk] for kk in ("number_test", "slip", "term", "bad_expanded") if kk in ev2}}

    s.hint_level = min(s.hint_level + 1, len(LADDER))
    rung = LADDER[s.hint_level - 1]
    opener = "Not quite yet. " if attempt else ""
    squash = lambda t: re.sub(r"\s+", "", checker.normalise(t)).lower()
    if attempt and squash(attempt) == squash(s.lines[k - 1]):
        opener = f"That's the same as the line {k} you wrote before. "

    if rung == "nudge":
        mis = (s.note or {}).get("misconception")
        if ev.get("slip") == "sign":
            body = (f"Look closely at the signs. Something happened to the {ev.get('term')} "
                    f"between {prev} and line {k}. What should its sign be?")
        elif mis:
            body = f"Think about this: {mis}. Where does that happen in line {k}?"
        else:
            body = (f"Read {prev}, then line {k}, one term at a time. Exactly one piece changed when it "
                    f"shouldn't have. Which one?")
    elif rung == "number_test":
        body = _number_test_text(ev, prev, f"line {k}" if not attempt else "your new line", s.var) or \
            f"Pick a small number for {s.var}, put it into {prev} and line {k}, and compare both sides."
        body += " Which term makes the difference?"
    elif rung == "side_by_side":
        if ev.get("prev_expanded") and ev.get("bad_expanded"):
            body = (f"Move everything to one side and open all the brackets. {prev.capitalize()} becomes "
                    f"{ev['prev_expanded']} = 0, but line {k} becomes {ev['bad_expanded']} = 0. "
                    f"Spot the term that doesn't match, then rewrite line {k}.")
        else:
            body = f"Write {prev} and line {k} one under the other and circle the part that changed."
    elif rung == "fill_blank":
        body = f"Fill in the blank to get line {k}: {_blank(s)}"
    else:  # show_line - the most we ever reveal
        cl = (s.note or {}).get("correct_line")
        body = (f"Let's do this one together. Line {k} should be:  {cl}. "
                f"Before you continue, tell me in your own words: why is this right and your version wasn't?"
                if cl else
                f"Let's slow down. Copy {prev} again, change only ONE small thing, and show me. "
                f"We'll check together.")
    s.say(opener + body, "hint", student_said=student_said,
          draft_ctx=f"Hint level {s.hint_level} of {len(LADDER)} ({rung}).")
    return view(s)


def _blank(s: Session) -> str:
    """The corrected line with the piece the student got wrong replaced by a blank."""
    cl = (s.note or {}).get("correct_line")
    bad = s.lines[s.first_wrong - 1]
    if not cl:
        return f"{bad}  (one sign or number here needs changing)"
    a, b = cl.split(), bad.split()
    if len(a) == len(b):
        out = [("__" if x != y else x) for x, y in zip(a, b)]
        if "__" in out:
            return " ".join(out)
    # different shape: blank out every number that differs from the student's line
    nums_bad = set(re.findall(r"\d+", bad))
    return re.sub(r"[+\-]\s*\d+", lambda m: "__" if re.sub(r"\D", "", m.group()) not in nums_bad
                  else m.group(), cl)


# ---------------------------------------------------------------- view

def view(s: Session) -> dict:
    reveal = s.stage != "find"
    return {
        "session": s.id,
        "stage": s.stage,
        "question": s.question,
        "var": s.var,
        "method": s.check.method,
        "lines": [
            {"n": i, "text": t,
             "state": ("broken" if reveal and i == s.first_wrong else
                       "carried" if reveal and s.first_wrong and i > s.first_wrong else
                       "ok" if reveal else "unknown")}
            for i, t in enumerate(s.lines, 1)
        ],
        "first_wrong": s.first_wrong if reveal else None,
        "hint_level": s.hint_level,
        "ladder": LADDER,
        "work": s.work,
        "taps": s.taps,
        "history": s.history,
        "summary": s.summary() if s.stage in ("reflect", "done") else None,
        "language": s.language,
    }

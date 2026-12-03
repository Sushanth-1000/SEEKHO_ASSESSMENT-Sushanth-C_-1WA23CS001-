"""Deterministic step checker.

The vision model only *reads* the notebook. Whether a line is right or wrong is
decided here, with SymPy, so the verdict does not depend on an LLM doing maths.

Idea: every line of a correct solution to an equation must have the same
solution set as the question. The first line whose solution set changes is the
line where the student's thinking broke. Later lines that only carry that
mistake forward are not blamed.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor)

_UNICODE = {
    "²": "^2", "³": "^3", "−": "-", "–": "-", "—": "-", "×": "*", "÷": "/",
    "·": "*", "√": "sqrt", "π": "pi", "＝": "=", " ": " ",
}


def normalise(text: str) -> str:
    """Turn handwriting-style maths into something SymPy can parse."""
    s = text.strip()
    for k, v in _UNICODE.items():
        s = s.replace(k, v)
    s = re.sub(r"^\s*(\(?[ivx]+\)|\d+[.)])\s+", "", s)   # drop "1." / "(ii)" numbering
    s = re.sub(r"^\s*(=>|⇒|→|∴|so|hence|therefore)\s*", "", s, flags=re.I)
    s = s.replace("⇒", " ").replace("=>", " ")
    s = re.sub(r"(\d),(\d{3})", r"\1\2", s)               # 1,000 -> 1000
    return s.strip().rstrip(".")


def _parse(expr: str, var: sp.Symbol):
    local = {var.name: var, "e": sp.E}
    return parse_expr(expr, local_dict=local, transformations=TRANSFORMS, evaluate=True)


@dataclass
class Line:
    n: int                      # 1-based line number, as the student sees it
    text: str                   # exactly as transcribed
    kind: str = "unparsed"      # equation | answer | expression | unparsed
    status: str = "unchecked"   # ok | wrong | unchecked
    lhs_minus_rhs: object = None
    solutions: object = None
    expr: object = None
    lhs: object = None
    rhs: object = None


@dataclass
class CheckResult:
    var: str
    lines: list[Line]
    reference: object = None              # solution set of the question
    first_wrong: int | None = None        # 1-based
    method: str = "sympy"                 # sympy | llm | none
    evidence: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "var": self.var,
            "first_wrong": self.first_wrong,
            "method": self.method,
            "lines": [
                {"n": l.n, "text": l.text, "kind": l.kind, "status": l.status}
                for l in self.lines
            ],
        }


_ANSWER_SPLIT = re.compile(r"\s*(?:,|;|\bor\b|\band\b)\s*", re.I)


def parse_line(text: str, var: sp.Symbol) -> Line:
    line = Line(n=0, text=text)
    s = normalise(text)
    if not s:
        return line
    try:
        # "x = 3 or x = -1/2" -> answer line (a set of values)
        parts = [p for p in _ANSWER_SPLIT.split(s) if p]
        if len(parts) >= 1 and all(re.fullmatch(rf"\s*{var.name}\s*=\s*[^=]+", p) for p in parts) \
                and all(_parse(p.split("=")[1], var).free_symbols == set() for p in parts):
            vals = {sp.nsimplify(_parse(p.split("=")[1], var)) for p in parts}
            line.kind, line.solutions = "answer", sp.FiniteSet(*vals)
            return line
        if s.count("=") == 1:
            lhs, rhs = s.split("=")
            L, R = _parse(lhs, var), _parse(rhs, var)
            d = sp.expand(L - R)
            line.kind, line.lhs_minus_rhs, line.lhs, line.rhs = "equation", d, L, R
            if d.free_symbols <= {var}:
                line.solutions = sp.solveset(d, var, domain=sp.S.Reals)
            return line
        if "=" not in s:
            line.kind, line.expr = "expression", sp.expand(_parse(s, var))
            return line
    except Exception:  # noqa: BLE001 - anything unparseable is left to the tutor/LLM
        pass
    return line


def guess_var(texts: list[str]) -> str:
    joined = " ".join(normalise(t) for t in texts)
    for cand in ("x", "y", "a", "n", "t", "p", "k", "m"):
        if re.search(rf"(?<![A-Za-z]){cand}(?![A-Za-z])", joined):
            return cand
    return "x"


def check_steps(question_math: str | None, lines: list[str], var: str | None = None) -> CheckResult:
    """Find the first line whose maths no longer agrees with the question."""
    var = var or guess_var(([question_math] if question_math else []) + lines)
    v = sp.Symbol(var, real=True)
    parsed = []
    for i, t in enumerate(lines, 1):
        ln = parse_line(t, v)
        ln.n = i
        parsed.append(ln)

    res = CheckResult(var=var, lines=parsed)

    # Reference = the question's solution set if we can read it, else the first parsed line.
    ref = None
    if question_math:
        q = parse_line(question_math, v)
        if q.solutions is not None:
            ref = q.solutions
            res.evidence["question_d"] = q.lhs_minus_rhs
            res.evidence["question_line"] = q
    ref_line = None
    if ref is None:
        for ln in parsed:
            if ln.solutions is not None:
                ref, ref_line = ln.solutions, ln
                break
    res.reference = ref

    prev_expr = None
    prev_ok = None
    for ln in parsed:
        if ln.solutions is not None and ref is not None:
            ln.status = "ok" if ln.solutions == ref else "wrong"
        elif ln.kind == "expression":
            if prev_expr is not None:
                ln.status = "ok" if sp.simplify(ln.expr - prev_expr) == 0 else "wrong"
            else:
                ln.status = "ok"
            prev_expr = ln.expr if ln.status == "ok" else prev_expr
        if ln is ref_line:
            ln.status = "ok"
        if ln.status == "wrong" and res.first_wrong is None:
            res.first_wrong = ln.n
            res.evidence.update(_evidence(prev_ok or res.evidence.get("question_line"), ln, v))
        if ln.status == "ok" and res.first_wrong is None:
            prev_ok = ln

    res.evidence.pop("question_line", None)
    res.evidence.pop("question_d", None)
    if all(l.status == "unchecked" for l in parsed):
        res.method = "none"
    return res


def _evidence(prev: Line | None, bad: Line, v: sp.Symbol) -> dict:
    """Facts a teacher would point at, computed - never the corrected line itself."""
    ev: dict = {"var": v.name}
    if prev is not None and prev.n:
        ev["prev_n"] = prev.n
    if prev is None or prev.lhs_minus_rhs is None or bad.lhs_minus_rhs is None:
        return ev
    prev_d, bad_d = prev.lhs_minus_rhs, bad.lhs_minus_rhs
    # "Bring everything to one side and expand - does it still match the line above?"
    ev["prev_expanded"] = _pretty(prev_d)
    ev["bad_expanded"] = _pretty(bad_d)
    # Number test: a small value where the line above is balanced differently from this line.
    for val in [1, 2, -1, 3, 0, -2, 5]:
        a, b = prev_d.subs(v, val), bad_d.subs(v, val)
        if a != b and not _proportional(prev_d, bad_d):
            ev["number_test"] = {
                "value": val,
                "prev": [_pretty(prev.lhs.subs(v, val)), _pretty(prev.rhs.subs(v, val))],
                "bad": [_pretty(bad.lhs.subs(v, val)), _pretty(bad.rhs.subs(v, val))],
            }
            break
    # Which term changed? (a sign slip shows up as one term differing by twice itself)
    diff = sp.expand(bad_d - prev_d)
    terms = sp.Add.make_args(diff)
    if diff != 0 and len(terms) == 1:
        t = terms[0]
        if sp.expand(-t / 2) in sp.Add.make_args(prev_d):
            ev["slip"], ev["term"] = "sign", _pretty(sp.expand(-t / 2))
        else:
            ev["slip"], ev["term"] = "one-term", _pretty(t)
    return ev


def _proportional(a, b) -> bool:
    try:
        r = sp.simplify(a / b)
        return r.free_symbols == set() and r != 0
    except Exception:  # noqa: BLE001
        return False


def _pretty(e) -> str:
    s = str(e).replace("**", "^").replace("*", "")
    return s


def same_as_reference(text: str, reference, var: str) -> bool:
    """Is the student's new line (or answer) consistent with the question?"""
    if reference is None:
        return False
    ln = parse_line(text, sp.Symbol(var, real=True))
    return ln.solutions is not None and ln.solutions == reference


def looks_like_maths(text: str, var: str) -> bool:
    ln = parse_line(text, sp.Symbol(var, real=True))
    return ln.kind in ("equation", "answer")


def is_final_answer(text: str, var: str) -> bool:
    return parse_line(text, sp.Symbol(var, real=True)).kind == "answer"


def answer_strings(reference) -> list[str]:
    """Strings that would give the final answer away (used by the leak guard)."""
    out = []
    if isinstance(reference, sp.FiniteSet):
        for val in reference:
            out.append(str(val))
            if not val.is_integer:
                out.append(f"{float(val):g}")
    return out


def pick_test_value(rng: random.Random | None = None) -> int:
    return (rng or random).choice([1, 2, -1, 3])

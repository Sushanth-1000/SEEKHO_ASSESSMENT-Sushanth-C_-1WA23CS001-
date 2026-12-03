"""Run with:  python -m pytest -q"""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import checker, tutor

ROOT = Path(__file__).parent.parent


def reading(sample):
    return json.loads((ROOT / "samples" / f"{sample}.json").read_text(encoding="utf-8"))["reading"]


# ---------------------------------------------------------------- checker

def test_finds_first_broken_line_not_carried_ones():
    r = checker.check_steps("2x^2 - 7x + 3 = 0", reading("1_riya_quadratic")["lines"])
    assert r.first_wrong == 3
    assert [l.status for l in r.lines] == ["ok", "ok", "wrong", "wrong", "wrong"]
    assert r.evidence["slip"] == "sign"


def test_linear_bracket_slip():
    r = checker.check_steps("5x - 3(x - 4) = 20", reading("2_arjun_linear")["lines"])
    assert r.first_wrong == 2
    assert r.evidence["number_test"]["value"] == 1


def test_correct_work_has_no_error():
    r = checker.check_steps("x^2 - 5x + 6 = 0", ["x^2 - 3x - 2x + 6 = 0", "x(x - 3) - 2(x - 3) = 0",
                                                  "(x - 2)(x - 3) = 0", "x = 2 or x = 3"])
    assert r.first_wrong is None


@pytest.mark.parametrize("text", ["2x² − 7x + 3 = 0", "2x^2-7x+3=0", "⇒ 2x^2 - 7x + 3 = 0"])
def test_handwriting_symbols_are_normalised(text):
    reference = checker.check_steps("2x^2-7x+3=0", ["2x^2-7x+3=0"]).reference
    assert checker.same_as_reference(text, reference, "x")


# ---------------------------------------------------------------- tutor journeys

def test_quick_student():
    s, v = tutor.start(reading("1_riya_quadratic"))
    v = tutor.tap(s, 3)
    assert v["stage"] == "fix"
    v = tutor.message(s, "2x(x-3) - 1(x-3) = 0")
    assert v["stage"] == "finish"
    v = tutor.message(s, "(2x-1)(x-3) = 0")
    v = tutor.message(s, "x = 1/2 or x = 3")
    assert v["stage"] == "reflect"
    v = tutor.message(s, "When I take -1 common, both signs in the bracket flip.")
    assert v["stage"] == "done"
    assert v["summary"]["profile"] == "Got it quickly"
    assert v["summary"]["hints_used"] == 0


def test_confused_student_climbs_ladder_but_never_sees_final_answer():
    s, v = tutor.start(reading("2_arjun_linear"))
    for n in (4, 3, 1):
        v = tutor.tap(s, n)
    assert v["stage"] == "fix" and s.found_by == "shown"
    for said in ["5x + 3x + 12 = 20", "i dont get it", "why??", "I'm stuck", "idk"]:
        v = tutor.message(s, said)
    assert s.hint_level == len(tutor.LADDER)
    tutor_text = " ".join(m["text"] for m in v["history"] if m["role"] == "tutor").replace(" ", "")
    assert "x=4" not in tutor_text                     # final answer never given
    v = tutor.message(s, "because minus 3 times minus 4 is plus 12")
    assert "own words" in v["history"][-1]["text"]
    v = tutor.message(s, "5x - 3x + 12 = 20")
    v = tutor.message(s, "2x = 8")
    v = tutor.message(s, "x = 5")
    assert "Put x = 5 back" in v["history"][-1]["text"]
    v = tutor.message(s, "x = 4")
    v = tutor.message(s, "minus times minus is plus")
    assert v["summary"]["profile"] == "Needed more support"
    assert v["summary"]["teacher_flag"] is True


def test_broken_line_hidden_until_found():
    s, v = tutor.start(reading("2_arjun_linear"))
    assert v["first_wrong"] is None
    assert all(l["state"] == "unknown" for l in v["lines"])


def test_leak_guard_blocks_answer():
    s, _ = tutor.start(reading("2_arjun_linear"))
    assert s._leaks("So the answer is x = 4!", "Check line 2.")
    assert s._leaks("Line 2 should be 5x - 3x + 12 = 20", "Check line 2.")
    assert not s._leaks("Look at the sign of 12 in line 2.", "Check line 2.")


# ---------------------------------------------------------------- web API

def test_api_sample_flow():
    from server import app
    c = TestClient(app)
    assert c.get("/").status_code == 200
    v = c.post("/api/analyze", data={"sample": "1_riya_quadratic"}).json()
    v = c.post("/api/tap", json={"session": v["session"], "line": 3}).json()
    assert v["first_wrong"] == 3
    v = c.post("/api/message", json={"session": v["session"], "text": "2x(x-3)-1(x-3)=0"}).json()
    assert v["stage"] == "finish"


def test_upload_without_key_explains_itself(monkeypatch):
    from server import app
    from app import llm
    monkeypatch.setattr(llm, "available", lambda: False)
    c = TestClient(app)
    r = c.post("/api/analyze", files={"file": ("a.jpg", b"123", "image/jpeg")})
    assert r.status_code == 400 and "API key" in r.json()["detail"]

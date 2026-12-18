"""Smoke tests for the persona harness using the rule extractor. Not recorded as results."""
import json

import pytest
from fastapi.testclient import TestClient

from evals.persona_server import create


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("PERSONA_EXTRACTOR", "rules")
    return TestClient(create(out_dir=str(tmp_path))), tmp_path


def play(c, pid, conv, turns):
    s = c.post("/start", json={"persona_id": pid, "conv": conv}).json()
    for t in turns:
        c.post("/say", json={"session": s["session"], "text": t})
    return s, c.post("/end", json={"session": s["session"]}).json()


def test_personas_file_has_the_fixed_n():
    spec = json.load(open("evals/personas/personas.json", encoding="utf-8"))
    assert spec["n_personas"] == len(spec["personas"]) == 10
    assert all(len(p["conversations"]) == spec["conversations_per_persona"] for p in spec["personas"])


def test_clean_booking_is_scored(client):
    c, _ = client
    _, end = play(c, "P01", 0, ["book a table in mumbai tomorrow 8 pm for 4 people", "Rohit Malhotra", "rohit.p01a@example.com", "yes"])
    assert end["success"] and len(end["new_confirmed"]) == 1


def test_never_commits_means_no_booking(client):
    c, _ = client
    _, end = play(c, "P05", 0, ["book a table in delhi tomorrow 8 pm for 2 people", "Sam Roy", "sam@example.com", "maybe", "let me check with my wife"])
    assert end["success"] and end["new_confirmed"] == []


def test_transcript_is_saved_word_for_word(client):
    c, tmp = client
    play(c, "P01", 0, ["hello there"])
    rows = [json.loads(l) for l in open(tmp / "transcripts.jsonl", encoding="utf-8")]
    assert [r["event"] for r in rows] == ["start", "turn", "end"]
    assert rows[1]["user"] == "hello there" and rows[1]["agent"]


def test_slot_taken_event_fires_after_the_summary(client):
    c, _ = client
    s, end = play(c, "P09", 0, ["jaipur tomorrow 7 pm for 2 people", "Dev Patel", "dev.p09a@example.com", "yes"])
    assert end["new_confirmed"] == []  # the rival booking filled the slot, so the yes could not book it


def test_unknown_session_and_persona(client):
    c, _ = client
    assert c.post("/start", json={"persona_id": "P99", "conv": 0}).status_code == 404
    assert c.post("/say", json={"session": "nope", "text": "x"}).status_code == 404

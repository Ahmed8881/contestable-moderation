import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from app import create_app  # noqa: E402


def client(tmp_path):
    return create_app(db_path=tmp_path / "t.db").test_client()


def test_decision_is_explained(tmp_path):
    r = client(tmp_path).post("/moderate", json={"text": "you are a stupid idiot"}).get_json()
    assert r["removed"] is True
    assert r["because_of"] and all("term" in t for t in r["because_of"])


def test_appeal_requires_reason(tmp_path):
    c = client(tmp_path)
    did = c.post("/moderate", json={"text": "hello"}).get_json()["decision_id"]
    assert c.post(f"/decisions/{did}/appeal", json={}).status_code == 400
    assert c.post("/decisions/999/appeal", json={"reason": "x"}).status_code == 404


def test_overturned_appeal_retrains_model(tmp_path):
    c = client(tmp_path)
    text = "click here to read the report on the attack"
    d = c.post("/moderate", json={"text": text}).get_json()
    aid = c.post(f"/decisions/{d['decision_id']}/appeal",
                 json={"reason": "this is news reporting"}).get_json()["appeal_id"]
    assert [a["id"] for a in c.get("/appeals").get_json()] == [aid]
    assert c.post(f"/appeals/{aid}/resolve", json={"overturn": True}).get_json()["status"] == "overturned"
    assert c.post(f"/appeals/{aid}/resolve", json={"overturn": True}).status_code == 404
    assert c.get("/transparency").get_json()["overturned"] == 1
    assert c.get("/appeals").get_json() == []


def test_appeal_records_context_and_perceived_reason(tmp_path):
    c = client(tmp_path)
    d = c.post("/moderate", json={"text": "journalists reported the attack, click here"}).get_json()
    c.post(f"/decisions/{d['decision_id']}/appeal", json={
        "reason": "documentation", "context": "I am a local reporter", "perceived_reason": "the word attack"})
    a = c.get("/appeals").get_json()[0]
    assert a["context"] == "I am a local reporter" and a["perceived_reason"] == "the word attack"
    assert c.get(f"/decisions/{d['decision_id']}").get_json()["appeal_status"] == "pending"
    assert c.get("/decisions/999").status_code == 404


def test_rejects_bad_input(tmp_path):
    c = client(tmp_path)
    assert c.post("/moderate", json={"text": 123}).status_code == 400
    assert c.post("/moderate", data="not json").status_code == 400
    assert c.post("/moderate", json={"text": "x" * 20000}).status_code == 413

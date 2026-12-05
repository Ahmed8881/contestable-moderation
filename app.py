"""Contestable content moderation: every automated decision is explained,
can be appealed by the affected user, and reviewed by a human whose verdict
feeds back into the model."""
import csv
import sqlite3
from pathlib import Path

from flask import Flask, jsonify, request
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

ROOT = Path(__file__).parent
SEED = ROOT / "data" / "seed.csv"
MAX_TEXT = 2000  # characters per post / appeal field


def load_seed():
    with open(SEED, newline="", encoding="utf-8") as f:
        return [(r["text"], int(r["label"])) for r in csv.DictReader(f)]


class Moderator:
    def __init__(self, examples):
        self.examples = list(examples)
        self.fit()

    def fit(self):
        texts, labels = zip(*self.examples)
        self.model = make_pipeline(TfidfVectorizer(ngram_range=(1, 2)), LogisticRegression())
        self.model.fit(texts, labels)

    def decide(self, text, k=3):
        p = float(self.model.predict_proba([text])[0][1])
        vec, clf = self.model[0], self.model[1]
        x = vec.transform([text])
        names = vec.get_feature_names_out()
        # contribution of each present term toward "remove"
        contrib = sorted(
            ((names[i], float(x[0, i] * clf.coef_[0][i])) for i in x.nonzero()[1]),
            key=lambda t: abs(t[1]), reverse=True,
        )[:k]
        return {"removed": p >= 0.5, "confidence": round(max(p, 1 - p), 3),
                "because_of": [{"term": t, "weight": round(w, 3)} for t, w in contrib]}


SCHEMA = """
CREATE TABLE IF NOT EXISTS decisions(id INTEGER PRIMARY KEY, text TEXT, removed INT, confidence REAL,
  given_reason TEXT);
CREATE TABLE IF NOT EXISTS appeals(id INTEGER PRIMARY KEY, decision_id INT REFERENCES decisions(id),
  reason TEXT, context TEXT, perceived_reason TEXT, status TEXT DEFAULT 'pending', reviewer_note TEXT);
"""


def create_app(db_path=ROOT / "moderation.db", examples=None):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 16 * 1024
    mod = Moderator(examples or load_seed())
    db = sqlite3.connect(db_path, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)

    def field(body, name):
        v = body.get(name, "")
        return v.strip()[:MAX_TEXT] if isinstance(v, str) else ""

    @app.post("/moderate")
    def moderate():
        text = field(request.get_json(silent=True) or {}, "text")
        if not text:
            return jsonify(error="text is required"), 400
        d = mod.decide(text)
        given = ", ".join(t["term"] for t in d["because_of"] if t["weight"] > 0)
        cur = db.execute("INSERT INTO decisions(text, removed, confidence, given_reason) VALUES (?,?,?,?)",
                         (text, d["removed"], d["confidence"], given))
        db.commit()
        return jsonify(decision_id=cur.lastrowid, **d)

    @app.post("/decisions/<int:did>/appeal")
    def appeal(did):
        body = request.get_json(silent=True) or {}
        reason = field(body, "reason")
        if not reason:
            return jsonify(error="a reason is required to appeal"), 400
        if not db.execute("SELECT 1 FROM decisions WHERE id=?", (did,)).fetchone():
            return jsonify(error="no such decision"), 404
        # context: situated knowledge the model lacks; perceived_reason: why the user thinks they were flagged
        cur = db.execute("INSERT INTO appeals(decision_id, reason, context, perceived_reason) VALUES (?,?,?,?)",
                         (did, reason, field(body, "context"), field(body, "perceived_reason")))
        db.commit()
        return jsonify(appeal_id=cur.lastrowid, status="pending"), 201

    @app.get("/appeals")
    def queue():
        rows = db.execute("""SELECT a.id, a.reason, a.context, a.perceived_reason, a.status,
                                    d.text, d.removed, d.confidence, d.given_reason
                             FROM appeals a JOIN decisions d ON d.id=a.decision_id
                             WHERE a.status='pending' ORDER BY d.confidence""").fetchall()
        return jsonify([dict(r) for r in rows])  # least-confident decisions reviewed first

    @app.get("/decisions/<int:did>")
    def decision(did):
        row = db.execute("""SELECT d.*, a.status AS appeal_status, a.reviewer_note
                            FROM decisions d LEFT JOIN appeals a ON a.decision_id=d.id
                            WHERE d.id=? ORDER BY a.id DESC""", (did,)).fetchone()
        return jsonify(dict(row)) if row else (jsonify(error="no such decision"), 404)

    @app.post("/appeals/<int:aid>/resolve")
    def resolve(aid):
        body = request.get_json(silent=True) or {}
        row = db.execute("""SELECT d.text, d.removed FROM appeals a JOIN decisions d ON d.id=a.decision_id
                            WHERE a.id=? AND a.status='pending'""", (aid,)).fetchone()
        if not row:
            return jsonify(error="no pending appeal"), 404
        overturned = bool(body.get("overturn"))
        db.execute("UPDATE appeals SET status=?, reviewer_note=? WHERE id=?",
                   ("overturned" if overturned else "upheld", field(body, "note"), aid))
        db.commit()
        if overturned:  # human verdict becomes a training label
            mod.examples.append((row["text"], int(not row["removed"])))
            mod.fit()
        return jsonify(status="overturned" if overturned else "upheld")

    @app.get("/transparency")
    def transparency():
        q = lambda s: db.execute(s).fetchone()[0]
        return jsonify(decisions=q("SELECT COUNT(*) FROM decisions"),
                       removed=q("SELECT COUNT(*) FROM decisions WHERE removed"),
                       appeals=q("SELECT COUNT(*) FROM appeals"),
                       overturned=q("SELECT COUNT(*) FROM appeals WHERE status='overturned'"))

    return app


if __name__ == "__main__":
    create_app().run()  # debug stays off; use `flask --app app run --debug` locally

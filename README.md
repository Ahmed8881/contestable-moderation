<div align="center">

# ⚖️ Contestable Moderation

**A content-moderation service users can argue with. Every automated removal shows its reasons, can be appealed, and goes to a human reviewer whose verdict retrains the model.**

[![CI](https://github.com/Ahmed8881/contestable-moderation/actions/workflows/ci.yml/badge.svg)](https://github.com/Ahmed8881/contestable-moderation/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Topic](https://img.shields.io/badge/HCI-contestable%20AI-purple)

</div>

---

## Why this exists

Activists, journalists and diaspora communities often have posts removed or quietly down-ranked. A classifier reacts to words like *attack*, *occupation* or *war*, even when the post is reporting or documenting events. Research on these users finds three problems:

- Users cannot see why a decision was made. There is *"a substantial disparity between the official explanations … and the reasons as perceived by users"* ([Shielding or Silencing?, GROUP '24](https://doi.org/10.1145/3633071)).
- Appeals are hard to reach and hard to win, because the mechanisms are opaque ([First Monday '24](https://doi.org/10.5210/fm.v29i4.13620)).
- Users fall back on self-censorship, workarounds and collective "appeal brigades". Design should support this **contest loop**, not suppress it ([Exploring Algorithmic Resistance, CSCW '25](https://doi.org/10.1145/3710970); [Silencing & Surging, CHI '26](https://doi.org/10.1145/3772318.3790994)).

This repo is a small, inspectable testbed for one answer: treat contestability as a first-class feature of the system.

## Design: the five dimensions of contestability

The features follow the framework in [*Beyond Trust: Designing Contestable AI for Farmers* (ICIRR '26)](https://doi.org/10.48340/icirr2026_27), applied here to moderation:

| Dimension | What the system does | Endpoint |
|---|---|---|
| **Visibility** | Each decision returns the terms that pushed it toward removal, plus a confidence score | `POST /moderate` |
| **Negotiability** | An appeal needs a reason, and the user can add context the model lacks ("I'm a local reporter") | `POST /decisions/{id}/appeal` |
| **Reversibility** | When a reviewer overturns a decision, it becomes a training label and the model is refit | `POST /appeals/{id}/resolve` |
| **Accountability** | Reviewer notes, a per-decision audit view, and a public transparency report | `GET /decisions/{id}`, `GET /transparency` |
| **Situated alignment** | The appeals queue shows **the reason the model gave next to the reason the user perceives**, so reviewers and researchers can measure the gap | `GET /appeals` |

The review queue puts the **least confident decisions first**, so human attention goes where the model is most likely to be wrong.

```mermaid
flowchart LR
  P[Post] --> M[Classifier + term attribution]
  M -->|decision + reasons| U[User]
  U -->|appeal: reason, context, perceived reason| Q[Review queue<br/>least confident first]
  Q --> R[Human reviewer]
  R -->|upheld| T[Transparency report]
  R -->|overturned| L[New training label] --> M
  R --> T
```

## Quick start

```bash
git clone https://github.com/Ahmed8881/contestable-moderation && cd contestable-moderation
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py                                     # http://127.0.0.1:5000
python -m pytest -q
```

A full contest loop:

```bash
curl -s -X POST localhost:5000/moderate -H "Content-Type: application/json" \
  -d '{"text":"journalists reported the attack on the hospital, click here"}'

curl -s -X POST localhost:5000/decisions/1/appeal -H "Content-Type: application/json" \
  -d '{"reason":"this is news reporting","context":"I am a local journalist","perceived_reason":"the word attack"}'

curl -s localhost:5000/appeals
curl -s -X POST localhost:5000/appeals/1/resolve -H "Content-Type: application/json" \
  -d '{"overturn":true,"note":"reporting context"}'
curl -s localhost:5000/transparency
```

## Proposed study (protocol, not yet conducted)

**RQ1:** Does contestability (being able to appeal, add context and see the result) change perceived fairness and trust compared with explanation alone?
**RQ2:** How large is the gap between the reason the model gives and the reason users perceive, and what do users' appeals say?

- **Design:** between subjects, three conditions: (a) verdict only, (b) verdict + reasons, (c) verdict + reasons + appeal.
- **Participants:** 30–45 adults who post about social or political topics, recruited ethically. Vignette posts only, so no participant's real content is used.
- **Measures:** perceived procedural fairness, trust, sense of agency, and how often participants say they would self-censor later. Appeal texts get reflexive thematic analysis.
- **Ethics:** informed consent, no collection of real posts, data stored locally and de-identified, and REB approval obtained before running.

## Security and privacy

- Debug mode is off by default. The request body is capped at 16 KB and each text field at 2,000 characters. Non-string and non-JSON input is rejected.
- All SQL uses parameterised queries. The SQLite DB stays local and is git-ignored.
- CI runs with a read-only token. Dependabot is enabled. See [SECURITY.md](SECURITY.md) to report a vulnerability.

## Limitations

- The 30-row seed set is **synthetic and English-only**. Real moderation needs multilingual data in its cultural context: Arabic, Arabizi and code-switching.
- Term attribution is faithful for this linear model but would not carry over to transformers.
- Retraining on single overturns is naive. A malicious reviewer could poison the model, and in practice you'd want multiple reviewers per appeal.
- There's no authentication. Reviewer endpoints must not be exposed publicly as they are.

## Author

**Muhammad Ahmed Butt**: [GitHub](https://github.com/Ahmed8881) · [Portfolio](https://ahmed-butt.vercel.app/)
MIT licensed.

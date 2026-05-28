from __future__ import annotations

from dataclasses import dataclass
from time import time
from uuid import uuid4

from app.state import Queue


DOMAIN_SIGNALS: dict[Queue, dict[str, float]] = {
    "SD": {
        "sales": 2.0,
        "sales order": 3.0,
        "customer": 2.0,
        "pricing": 3.0,
        "discount": 2.5,
        "billing": 2.0,
        "delivery": 1.5,
    },
    "MM": {
        "purchase order": 3.0,
        "vendor": 2.5,
        "goods receipt": 3.0,
        "invoice": 2.0,
        "gr/ir": 3.0,
        "material": 1.5,
        "procurement": 2.0,
    },
    "PP": {
        "mrp": 3.0,
        "planned order": 2.5,
        "production order": 3.0,
        "bom": 2.5,
        "routing": 2.0,
        "work center": 2.0,
        "capacity": 1.5,
    },
    "FICO": {
        "cost center": 3.0,
        "profit center": 2.5,
        "gl": 2.0,
        "g/l": 2.0,
        "asset": 2.0,
        "depreciation": 2.5,
        "settlement": 2.0,
        "controlling": 2.0,
    },
}


@dataclass(frozen=True)
class Disposition:
    queue: Queue
    scores: dict[str, float]
    confidence: float
    contested: bool
    contested_between: list[str]
    rationale: str


def create_ticket_ref() -> str:
    return f"TCK-{uuid4().hex[:8].upper()}"


def dispose_ticket(title: str, description: str) -> Disposition:
    text = f"{title} {description}".lower()
    scores = {
        queue: sum(weight for phrase, weight in signals.items() if phrase in text)
        for queue, signals in DOMAIN_SIGNALS.items()
    }
    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    winner, winner_score = ranked[0]
    runner_up, runner_up_score = ranked[1]

    if winner_score == 0:
        return Disposition(
            queue="SD",
            scores=scores,
            confidence=0.0,
            contested=True,
            contested_between=list(scores),
            rationale="No strong functional signal found; defaulting to SD for triage.",
        )

    total = sum(scores.values()) or 1.0
    margin = winner_score - runner_up_score
    confidence = round((winner_score / total + margin / winner_score) / 2, 3)
    contested = runner_up_score > 0 and runner_up_score >= winner_score * 0.6
    contested_between = [winner, runner_up] if contested else []
    rationale = f"Selected {winner} from weighted SAP domain signals."
    return Disposition(winner, scores, confidence, contested, contested_between, rationale)


def generate_candidates(queue: Queue, ticket_ref: str, priority: str) -> list[dict]:
    base_tcodes: dict[Queue, list[str]] = {
        "SD": ["V/08", "VK11", "VA01"],
        "MM": ["OMEC", "ME21N", "MIGO"],
        "PP": ["OPPQ", "MD01", "CO01"],
        "FICO": ["OKKP", "KS01", "FB01"],
    }
    tcodes = base_tcodes[queue]
    strategies = [
        ("comprehensive", "Apply configuration, create data, and run a regression test."),
        ("config_first", "Apply configuration first, then defer master data creation."),
        ("targeted", "Apply only the highest-confidence corrective step."),
    ]
    candidates = []
    for index, (strategy, summary) in enumerate(strategies, start=1):
        candidates.append(
            {
                "candidate_id": f"{ticket_ref}-{index}",
                "domain": queue,
                "strategy": strategy,
                "summary": summary,
                "priority": priority,
                "steps": [
                    {"category": "configuration", "tcode": tcodes[0], "action": f"{queue} configuration update"},
                    {"category": "data", "tcode": tcodes[1], "action": f"{queue} master data or document payload"},
                    {"category": "test", "tcode": tcodes[2], "action": f"{queue} validation transaction"},
                ],
                "score": round(1.0 - index * 0.11, 2),
            }
        )
    return candidates


def choose_candidate(candidates: list[dict], accepted_candidate_id: str = "") -> dict:
    if accepted_candidate_id:
        for candidate in candidates:
            if candidate["candidate_id"] == accepted_candidate_id:
                return candidate
    return max(candidates, key=lambda candidate: candidate["score"])


def build_bundle(candidate: dict) -> dict:
    return {
        "bundle_id": f"BND-{uuid4().hex[:8].upper()}",
        "candidate_id": candidate["candidate_id"],
        "domain": candidate["domain"],
        "strategy": candidate["strategy"],
        "steps": candidate["steps"],
    }


def execute_bundle(bundle: dict) -> dict:
    session_id = f"S4H-{uuid4().hex[:10].upper()}"
    results = []
    for position, step in enumerate(bundle["steps"], start=1):
        results.append(
            {
                "position": position,
                "category": step["category"],
                "tcode": step["tcode"],
                "status": "success",
                "message": f"Executed {step['action']} in session {session_id}.",
            }
        )
    return {
        "session_id": session_id,
        "single_session": True,
        "started_at": int(time()),
        "overall_status": "success",
        "test_passed": True,
        "results": results,
    }

from __future__ import annotations

from typing import Any, Literal, TypedDict


Queue = Literal["SD", "MM", "PP", "FICO"]


class TicketState(TypedDict, total=False):
    """State shared by every node in the workflow."""

    title: str
    description: str
    priority: str
    ticket_ref: str

    queue: Queue
    queue_scores: dict[str, float]
    disposition_confidence: float
    disposition_rationale: str
    contested: bool
    contested_between: list[str]
    reviewer_choice_queue: Queue
    reviewer: str
    actions_config_path: str

    candidates: list[dict[str, Any]]
    accepted_candidate_id: str
    accepted_candidate: dict[str, Any]

    bundle: dict[str, Any]
    execution_report: dict[str, Any]
    test_passed: bool

    feedback_record: dict[str, Any]
    action_log: list[str]
    node_tasks: dict[str, list[str]]
    custom_nodes_run: list[str]
    manual_review_required: bool
    fine_tuning_signal: str
    status: str

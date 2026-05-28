from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.state import TicketState


NodeAction = Callable[[TicketState], dict[str, Any] | None]


def add_action_log(state: TicketState, node_name: str, message: str) -> dict[str, Any]:
    """Append a readable audit message to the workflow state."""
    return {"action_log": [*state.get("action_log", []), f"{node_name}: {message}"]}


def record_node_visit(node_name: str) -> NodeAction:
    def action(state: TicketState) -> dict[str, Any]:
        return add_action_log(state, node_name, "node action hook executed")

    return action


def mark_p1_for_manual_review(state: TicketState) -> dict[str, Any] | None:
    if state.get("priority") == "P1":
        return {
            "manual_review_required": True,
            **add_action_log(state, "accept", "P1 ticket marked for manual review"),
        }
    return None


def _default_config_path() -> Path:
    return Path(__file__).resolve().parents[1] / "config" / "node_actions.json"


def load_visual_action_config(path: str | Path | None = None) -> dict[str, Any]:
    config_path = Path(path) if path else _default_config_path()
    if not config_path.exists():
        return {"nodes": {}}
    return json.loads(config_path.read_text(encoding="utf-8"))


def _condition_matches(state: TicketState, condition: dict[str, Any] | None) -> bool:
    if not condition:
        return True
    field = condition.get("field")
    if "equals" in condition:
        return state.get(field) == condition["equals"]
    if "contains" in condition:
        value = state.get(field, "")
        return condition["contains"].lower() in str(value).lower()
    return True


def _apply_declarative_action(node_name: str, state: TicketState, action: dict[str, Any]) -> dict[str, Any]:
    if not _condition_matches(state, action.get("when")):
        return {}

    action_type = action.get("type")
    if action_type == "add_log":
        return add_action_log(state, node_name, action.get("message", "manual visual action executed"))
    if action_type == "require_manual_review":
        message = action.get("message", "manual review required")
        return {"manual_review_required": True, **add_action_log(state, node_name, message)}
    if action_type == "set_state":
        field = action.get("field")
        if not field:
            return add_action_log(state, node_name, "set_state skipped because field is missing")
        return {field: action.get("value")}
    return add_action_log(state, node_name, f"unknown visual action type: {action_type}")


def _run_visual_node(node_name: str, state: TicketState, node_config: dict[str, Any]) -> TicketState:
    action_update: TicketState = {}
    tasks = node_config.get("tasks", [])
    if tasks:
        action_update["node_tasks"] = {**state.get("node_tasks", {}), node_name: tasks}

    for action in node_config.get("actions", []):
        result = _apply_declarative_action(node_name, {**state, **action_update}, action)
        if result:
            action_update.update(result)

    return action_update


def _run_attached_custom_nodes(
    node_name: str,
    state: TicketState,
    visual_config: dict[str, Any],
    visited: set[str] | None = None,
) -> TicketState:
    action_update: TicketState = {}
    nodes = visual_config.get("nodes", {})
    visited = visited or set()
    for custom_node in visual_config.get("custom_nodes", []):
        custom_id = custom_node.get("id")
        if custom_node.get("after") != node_name or not custom_id or custom_id in visited:
            continue

        visited.add(custom_id)
        custom_state: TicketState = {**state, **action_update}
        custom_update = {
            "custom_nodes_run": [*custom_state.get("custom_nodes_run", []), custom_id],
            **add_action_log(custom_state, custom_id, f"custom node executed after {node_name}"),
        }
        custom_update.update(_run_visual_node(custom_id, {**custom_state, **custom_update}, nodes.get(custom_id, {})))
        chained_update = _run_attached_custom_nodes(custom_id, {**custom_state, **custom_update}, visual_config, visited)
        custom_update.update(chained_update)
        action_update.update(custom_update)

    return action_update


# Add or remove manual actions here.
#
# Each key is a LangGraph node name from app/graph.py.
# Each function receives the current TicketState and may return state updates.
NODE_ACTIONS: dict[str, list[NodeAction]] = {
    "intake": [record_node_visit("intake")],
    "dispose": [record_node_visit("dispose")],
    "arbitrate": [record_node_visit("arbitrate")],
    "resolve_sd": [record_node_visit("resolve_sd")],
    "resolve_mm": [record_node_visit("resolve_mm")],
    "resolve_pp": [record_node_visit("resolve_pp")],
    "resolve_fico": [record_node_visit("resolve_fico")],
    "accept": [record_node_visit("accept"), mark_p1_for_manual_review],
    "bundle": [record_node_visit("bundle")],
    "execute": [record_node_visit("execute")],
    "learn": [record_node_visit("learn")],
}


def run_node_actions(node_name: str, state: TicketState, update: TicketState) -> TicketState:
    """Run manually configured actions for a node and merge their updates."""
    merged: TicketState = {**state, **update}
    action_update: TicketState = {}

    for action in NODE_ACTIONS.get(node_name, []):
        result = action({**merged, **action_update})
        if result:
            action_update.update(result)

    visual_config = load_visual_action_config(merged.get("actions_config_path"))
    node_config = visual_config.get("nodes", {}).get(node_name, {})
    action_update.update(_run_visual_node(node_name, {**merged, **action_update}, node_config))
    action_update.update(_run_attached_custom_nodes(node_name, {**merged, **action_update}, visual_config))

    return {**update, **action_update}

from __future__ import annotations

from uuid import uuid4

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from app.actions import run_node_actions
from app.services import (
    build_bundle,
    choose_candidate,
    create_ticket_ref,
    dispose_ticket,
    execute_bundle,
    generate_candidates,
)
from app.state import Queue, TicketState


class WorkflowApp:
    """LangGraph implementation of the SAP configuration workflow."""

    def __init__(self) -> None:
        self.graph = self._build_graph()

    def _build_graph(self):
        graph = StateGraph(TicketState)

        graph.add_node("intake", self._intake)
        graph.add_node("dispose", self._dispose)
        graph.add_node("arbitrate", self._arbitrate)
        graph.add_node("resolve_sd", self._resolve("SD"))
        graph.add_node("resolve_mm", self._resolve("MM"))
        graph.add_node("resolve_pp", self._resolve("PP"))
        graph.add_node("resolve_fico", self._resolve("FICO"))
        graph.add_node("accept", self._accept)
        graph.add_node("bundle", self._bundle)
        graph.add_node("execute", self._execute)
        graph.add_node("learn", self._learn)

        graph.add_edge(START, "intake")
        graph.add_edge("intake", "dispose")
        graph.add_conditional_edges(
            "dispose",
            self._route_after_dispose,
            {
                "arbitrate": "arbitrate",
                "resolve_sd": "resolve_sd",
                "resolve_mm": "resolve_mm",
                "resolve_pp": "resolve_pp",
                "resolve_fico": "resolve_fico",
            },
        )
        graph.add_conditional_edges(
            "arbitrate",
            self._route_after_arbitrate,
            {
                "resolve_sd": "resolve_sd",
                "resolve_mm": "resolve_mm",
                "resolve_pp": "resolve_pp",
                "resolve_fico": "resolve_fico",
            },
        )
        for node_name in ("resolve_sd", "resolve_mm", "resolve_pp", "resolve_fico"):
            graph.add_edge(node_name, "accept")
        graph.add_edge("accept", "bundle")
        graph.add_edge("bundle", "execute")
        graph.add_edge("execute", "learn")
        graph.add_edge("learn", END)

        return graph.compile(checkpointer=MemorySaver())

    def _route_after_dispose(self, state: TicketState) -> str:
        if state.get("contested"):
            return "arbitrate"
        return self._resolver_name(state["queue"])

    def _route_after_arbitrate(self, state: TicketState) -> str:
        return self._resolver_name(state["queue"])

    @staticmethod
    def _resolver_name(queue: Queue) -> str:
        return f"resolve_{queue.lower()}"

    @staticmethod
    def _thread_config(thread_id: str | None = None) -> dict:
        return {"configurable": {"thread_id": thread_id or uuid4().hex}}

    @staticmethod
    def _with_actions(node_name: str, state: TicketState, update: TicketState) -> TicketState:
        return run_node_actions(node_name, state, update)

    def _intake(self, state: TicketState) -> TicketState:
        update: TicketState = {
            "ticket_ref": state.get("ticket_ref") or create_ticket_ref(),
            "priority": state.get("priority", "P3"),
            "status": "intake_complete",
        }
        return self._with_actions("intake", state, update)

    def _dispose(self, state: TicketState) -> TicketState:
        disposition = dispose_ticket(state["title"], state["description"])
        update: TicketState = {
            "queue": disposition.queue,
            "queue_scores": disposition.scores,
            "disposition_confidence": disposition.confidence,
            "disposition_rationale": disposition.rationale,
            "contested": disposition.contested,
            "contested_between": disposition.contested_between,
            "status": "disposed",
        }
        return self._with_actions("dispose", state, update)

    def _arbitrate(self, state: TicketState) -> TicketState:
        queue = state.get("reviewer_choice_queue") or state["queue"]
        update: TicketState = {
            "queue": queue,
            "contested": False,
            "reviewer": state.get("reviewer", "auto"),
            "status": "arbitrated",
        }
        return self._with_actions("arbitrate", state, update)

    def _resolve(self, queue: Queue):
        def node(state: TicketState) -> TicketState:
            candidates = generate_candidates(queue, state["ticket_ref"], state.get("priority", "P3"))
            node_name = self._resolver_name(queue)
            update: TicketState = {"candidates": candidates, "status": f"resolved_{queue.lower()}"}
            return self._with_actions(node_name, state, update)

        return node

    def _accept(self, state: TicketState) -> TicketState:
        accepted = choose_candidate(state["candidates"], state.get("accepted_candidate_id", ""))
        update: TicketState = {
            "accepted_candidate_id": accepted["candidate_id"],
            "accepted_candidate": accepted,
            "status": "accepted",
        }
        return self._with_actions("accept", state, update)

    def _bundle(self, state: TicketState) -> TicketState:
        update: TicketState = {"bundle": build_bundle(state["accepted_candidate"]), "status": "bundled"}
        return self._with_actions("bundle", state, update)

    def _execute(self, state: TicketState) -> TicketState:
        report = execute_bundle(state["bundle"])
        update: TicketState = {
            "execution_report": report,
            "test_passed": report["test_passed"],
            "status": "executed",
        }
        return self._with_actions("execute", state, update)

    def _learn(self, state: TicketState) -> TicketState:
        update: TicketState = {
            "feedback_record": {
                "ticket_ref": state["ticket_ref"],
                "accepted_candidate_id": state["accepted_candidate_id"],
                "reviewer": state.get("reviewer", "auto"),
                "test_passed": state.get("test_passed", False),
            },
            "status": "complete",
        }
        return self._with_actions("learn", state, update)

    def run(self, title: str, description: str, priority: str = "P3", **overrides) -> TicketState:
        thread_id = overrides.pop("thread_id", None)
        config = self._thread_config(thread_id)
        state: TicketState = {
            "title": title,
            "description": description,
            "priority": priority,
            **overrides,
        }
        return self.graph.invoke(state, config)

    def stream(self, title: str, description: str, priority: str = "P3", **overrides):
        """Stream node-level LangGraph update events for one ticket."""
        thread_id = overrides.pop("thread_id", None)
        config = self._thread_config(thread_id)
        state: TicketState = {
            "title": title,
            "description": description,
            "priority": priority,
            **overrides,
        }
        yield from self.graph.stream(state, config, stream_mode="updates")

    def checkpoint_history(self, thread_id: str) -> list[dict]:
        """Return checkpoint history for a thread, newest checkpoint first."""
        history = []
        for snapshot in self.graph.get_state_history(self._thread_config(thread_id)):
            checkpoint_id = snapshot.config.get("configurable", {}).get("checkpoint_id", "")
            values = dict(snapshot.values or {})
            history.append(
                {
                    "checkpoint_id": checkpoint_id,
                    "created_at": getattr(snapshot, "created_at", None),
                    "next": list(snapshot.next or []),
                    "status": values.get("status", ""),
                    "ticket_ref": values.get("ticket_ref", ""),
                    "queue": values.get("queue", ""),
                    "values": values,
                    "config": snapshot.config,
                }
            )
        return history

    def checkpoint_state(self, thread_id: str, checkpoint_id: str | None = None) -> TicketState:
        """Read the latest state or a specific checkpoint state for a thread."""
        config = self._thread_config(thread_id)
        if checkpoint_id:
            config["configurable"]["checkpoint_id"] = checkpoint_id
        snapshot = self.graph.get_state(config)
        return dict(snapshot.values or {})

from __future__ import annotations

import argparse
import json
from uuid import uuid4

from app.graph import WorkflowApp


SAMPLES = [
    {
        "title": "Customer pricing discount not applying",
        "description": "Volume discount on sales orders is not picked up by the pricing procedure.",
        "priority": "P2",
    },
    {
        "title": "Vendor invoice blocked on GR/IR",
        "description": "Purchase order goods receipt posted but invoice verification shows a GR/IR mismatch.",
        "priority": "P1",
    },
    {
        "title": "MRP not generating planned orders",
        "description": "Material requirements planning completes but creates no planned orders for BOM components.",
        "priority": "P2",
    },
    {
        "title": "New cost center for R&D",
        "description": "Create a cost center in controlling area 1000 and assign it to a profit center.",
        "priority": "P3",
    },
]


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the standalone SAP LangGraph workflow.")
    parser.add_argument("--title", help="Ticket title")
    parser.add_argument("--description", help="Ticket description")
    parser.add_argument("--priority", default="P3", help="Ticket priority, for example P1 or P3")
    parser.add_argument("--reviewer-choice-queue", choices=["SD", "MM", "PP", "FICO"])
    parser.add_argument("--actions-config", help="Path to visual node task/action config JSON")
    parser.add_argument("--thread-id", help="LangGraph thread id for checkpointing")
    parser.add_argument("--stream", action="store_true", help="Stream LangGraph node update events")
    parser.add_argument("--time-travel", action="store_true", help="Run and print checkpoint history")
    parser.add_argument("--checkpoint-id", help="Print a specific checkpoint state after --time-travel")
    parser.add_argument("--json", action="store_true", help="Print the final state as JSON")
    parser.add_argument("--show-actions", action="store_true", help="Print manual node action log entries")
    parser.add_argument("--mermaid", action="store_true", help="Print the workflow graph Mermaid diagram")
    args = parser.parse_args()

    app = WorkflowApp()
    if args.mermaid:
        print(app.graph.get_graph().draw_mermaid())
        return

    tickets = [
        {"title": args.title, "description": args.description, "priority": args.priority}
    ] if args.title and args.description else SAMPLES

    for ticket in tickets:
        thread_id = args.thread_id or uuid4().hex[:12]
        if args.stream:
            print(f"{ticket['title']}")
            for event in app.stream(
                ticket["title"],
                ticket["description"],
                ticket.get("priority", "P3"),
                reviewer_choice_queue=args.reviewer_choice_queue,
                actions_config_path=args.actions_config,
                thread_id=thread_id,
            ):
                for node_name, update in event.items():
                    status = update.get("status", "updated") if isinstance(update, dict) else "updated"
                    print(f"  event: {node_name} -> {status}")
            continue

        final = app.run(
            ticket["title"],
            ticket["description"],
            ticket.get("priority", "P3"),
            reviewer_choice_queue=args.reviewer_choice_queue,
            actions_config_path=args.actions_config,
            thread_id=thread_id,
        )
        if args.time_travel:
            print(f"{final['ticket_ref']} | thread_id: {thread_id}")
            for index, checkpoint in enumerate(app.checkpoint_history(thread_id), start=1):
                next_nodes = ",".join(checkpoint["next"]) or "END"
                print(
                    f"  checkpoint {index}: {checkpoint['checkpoint_id']} | "
                    f"status={checkpoint['status'] or 'initial'} | next={next_nodes}"
                )
            if args.checkpoint_id:
                state = app.checkpoint_state(thread_id, args.checkpoint_id)
                print(json.dumps(state, indent=2))
            continue

        if args.json:
            print(json.dumps(final, indent=2))
            continue

        report = final["execution_report"]
        print(f"{final['ticket_ref']} | {ticket['title']}")
        print(f"  queue: {final['queue']} | status: {final['status']} | test_passed: {final['test_passed']}")
        print(f"  accepted: {final['accepted_candidate_id']} ({final['accepted_candidate']['strategy']})")
        print(f"  bundle: {final['bundle']['bundle_id']} | session: {report['session_id']}")
        print(f"  steps: {len(report['results'])}")
        if final.get("manual_review_required"):
            print("  manual_review_required: True")
        if args.show_actions:
            if final.get("custom_nodes_run"):
                print(f"  custom_nodes_run: {', '.join(final['custom_nodes_run'])}")
            for node_name, tasks in final.get("node_tasks", {}).items():
                print(f"  tasks[{node_name}]: {len(tasks)}")
            for entry in final.get("action_log", []):
                print(f"  action: {entry}")


if __name__ == "__main__":
    main()

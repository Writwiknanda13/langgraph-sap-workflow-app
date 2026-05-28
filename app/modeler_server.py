from __future__ import annotations

import argparse
import json
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.graph import WorkflowApp


APP_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = APP_ROOT / "config" / "node_actions.json"
SAMPLE_TICKETS_PATH = APP_ROOT / "data" / "sample_tickets.json"


class ModelerHandler(SimpleHTTPRequestHandler):
    """Static file server plus JSON persistence APIs for the graph modeler."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(APP_ROOT), **kwargs)

    def do_GET(self) -> None:
        if self.path == "/api/config":
            self._send_json(self._load_config())
            return
        if self.path == "/api/demo/tickets":
            self._send_json({"tickets": self._load_demo_tickets()})
            return
        super().do_GET()

    def do_POST(self) -> None:
        if self.path == "/api/config":
            self._save_config()
            return
        if self.path == "/api/demo/run":
            self._run_demo()
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Unknown endpoint")

    def _load_config(self) -> dict[str, Any]:
        if not CONFIG_PATH.exists():
            return {"custom_nodes": [], "nodes": {}}
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))

    def _save_config(self) -> None:
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            payload = self.rfile.read(content_length)
            config = json.loads(payload.decode("utf-8"))
            self._validate_config(config)
            CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
            CONFIG_PATH.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
            self._send_json({"saved": True, "path": str(CONFIG_PATH)})
        except ValueError as exc:
            self._send_json({"saved": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
        except Exception as exc:  # pragma: no cover - defensive server boundary
            self._send_json({"saved": False, "error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR)

    def _load_demo_tickets(self) -> list[dict[str, str]]:
        if not SAMPLE_TICKETS_PATH.exists():
            return []
        tickets = json.loads(SAMPLE_TICKETS_PATH.read_text(encoding="utf-8"))
        return tickets[:8]

    def _run_demo(self) -> None:
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            payload = self.rfile.read(content_length)
            request = json.loads(payload.decode("utf-8") or "{}")
            ticket = request.get("ticket") or (self._load_demo_tickets()[0] if self._load_demo_tickets() else {})
            if not ticket.get("title") or not ticket.get("description"):
                raise ValueError("A demo ticket requires title and description.")

            thread_id = request.get("thread_id") or f"demo-{uuid4().hex[:10]}"
            app = WorkflowApp()
            events = []
            for event in app.stream(
                ticket["title"],
                ticket["description"],
                ticket.get("priority", "P3"),
                thread_id=thread_id,
            ):
                for node_name, update in event.items():
                    events.append(
                        {
                            "node": node_name,
                            "status": update.get("status", "updated") if isinstance(update, dict) else "updated",
                            "update": update,
                        }
                    )

            final_state = app.checkpoint_state(thread_id)
            checkpoints = [
                {
                    "checkpoint_id": checkpoint["checkpoint_id"],
                    "status": checkpoint["status"] or "initial",
                    "next": checkpoint["next"] or ["END"],
                    "queue": checkpoint["queue"],
                    "ticket_ref": checkpoint["ticket_ref"],
                }
                for checkpoint in app.checkpoint_history(thread_id)
            ]
            self._send_json(
                {
                    "ticket": ticket,
                    "thread_id": thread_id,
                    "final": final_state,
                    "events": events,
                    "checkpoints": checkpoints,
                    "capabilities": {
                        "persistence": {
                            "enabled": True,
                            "config_path": str(CONFIG_PATH),
                            "description": "Graph modeler saves node/task/action config to project JSON.",
                        },
                        "fault_tolerance": {
                            "enabled": True,
                            "checkpointer": "MemorySaver",
                            "durable": False,
                            "description": "Checkpointing is enabled for recovery within this running process.",
                        },
                        "event_streaming": {
                            "enabled": True,
                            "events": len(events),
                            "description": "Workflow events were collected from graph.stream(..., stream_mode='updates').",
                        },
                        "checkpoints": {
                            "enabled": True,
                            "count": len(checkpoints),
                            "description": "State snapshots are captured at graph boundaries.",
                        },
                        "time_travel": {
                            "enabled": True,
                            "description": "Checkpoint history can be inspected newest-first for the same thread.",
                        },
                    },
                }
            )
        except ValueError as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
        except Exception as exc:  # pragma: no cover - defensive server boundary
            self._send_json({"error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR)

    @staticmethod
    def _validate_config(config: Any) -> None:
        if not isinstance(config, dict):
            raise ValueError("Config must be a JSON object.")
        if not isinstance(config.get("nodes"), dict):
            raise ValueError("Config must contain a 'nodes' object.")
        if "custom_nodes" in config and not isinstance(config["custom_nodes"], list):
            raise ValueError("'custom_nodes' must be a list.")

    def _send_json(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve the graph modeler with project-file persistence.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8000, type=int)
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), ModelerHandler)
    print(f"Graph modeler running at http://{args.host}:{args.port}/dashboard/")
    print(f"Persisting config to {CONFIG_PATH}")
    server.serve_forever()


if __name__ == "__main__":
    main()

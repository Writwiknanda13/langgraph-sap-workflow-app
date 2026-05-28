# Standalone SAP LangGraph Workflow App

This is a new standalone LangGraph application scaffold. It follows the attached workflow without modifying the existing `sap_pipeline_v8` package.

## Workflow

```text
START
  -> intake
  -> dispose
  -> arbitrate when routing is contested
  -> resolve_sd | resolve_mm | resolve_pp | resolve_fico
  -> accept
  -> bundle
  -> execute
  -> learn
  -> END
```

## Run

```bash
pip install -r requirements.txt
python -m app.cli
python -m app.cli --stream
python -m app.cli --time-travel
python -m app.cli --show-actions
python -m app.cli --mermaid
python -m app.cli --title "MRP not generating planned orders" --description "MRP run creates no planned orders for BOM components" --priority P2
```

## Visual Workflow Editor

Open the visual editor from `dashboard/index.html`.

Recommended local server with persistence:

```bash
python -m app.modeler_server
```

Then open `http://localhost:8000/dashboard/`.

The editor lets you click each LangGraph node, add manual tasks, add declarative actions, create custom tuning nodes, and persist the result to `config/node_actions.json` with **Persist To Project**. The Python workflow reads that file automatically. You can also run with a different config:

```bash
python -m app.cli --actions-config config/node_actions.json --show-actions
```

## Event Streaming

LangGraph event streaming is exposed through `WorkflowApp.stream(...)`, which uses `graph.stream(..., stream_mode="updates")` to emit node-level update events.

```bash
python -m app.cli --stream
```

## Checkpoint Time Travel

The graph compiles with a LangGraph checkpointer and exposes checkpoint history through `WorkflowApp.checkpoint_history(thread_id)`.

```bash
python -m app.cli --time-travel
python -m app.cli --time-travel --thread-id demo-thread
```

The CLI prints checkpoints newest-first with checkpoint IDs, state status, and next nodes. You can inspect one checkpoint state in the same process:

```bash
python -m app.cli --time-travel --checkpoint-id <checkpoint_id>
```

Current checkpointing uses `MemorySaver`, so checkpoint time travel is available within the running process. Use SQLite or Postgres checkpointers later if you need checkpoint history after process restarts.

If you use `python -m http.server 8000`, the editor still works but cannot write back to project files; use export/import or the dedicated `app.modeler_server` for persistence.

The dashboard also includes a **Capability Walkthrough**. Pick an example ticket and click **Run Capability Demo** to visualize:

- persisted graph model config
- in-memory checkpoint fault tolerance
- event streaming from `graph.stream`
- checkpoint history
- time-travel-ready checkpoint states
- final ticket resolution, bundle, execution session, and test verdict

## Manual Node Actions

Manual actions can be managed visually in `dashboard/index.html` or edited directly in `config/node_actions.json`.

Supported visual action types:

- `add_log` appends a message to `state.action_log`.
- `require_manual_review` sets `state.manual_review_required = True`.
- `set_state` writes a simple value to a state field.

Custom nodes are configured with an `after` attachment point. At runtime they execute as action-only tuning steps immediately after that node, and chained custom nodes are supported.

Code-based actions still live in `app/actions.py`.

To add an action to a LangGraph node:

1. Create a function that receives `TicketState`.
2. Return a dictionary with any state fields you want to update.
3. Add the function to `NODE_ACTIONS` under the node name.

Example:

```python
def require_reviewer_for_fico(state: TicketState) -> dict | None:
    if state.get("queue") == "FICO":
        return {"manual_review_required": True}
    return None

NODE_ACTIONS["accept"].append(require_reviewer_for_fico)
```

Current node names are `intake`, `dispose`, `arbitrate`, `resolve_sd`, `resolve_mm`, `resolve_pp`, `resolve_fico`, `accept`, `bundle`, `execute`, and `learn`.

## Files

- `app/state.py` defines the workflow state shared across nodes.
- `app/actions.py` defines manual node actions and the `NODE_ACTIONS` registry.
- `app/services.py` contains deterministic SAP domain routing, candidate generation, bundling, and simulated execution.
- `app/graph.py` builds and compiles the LangGraph `StateGraph`.
- `app/cli.py` runs sample tickets or a single ticket from the command line.
- `app/modeler_server.py` serves the dashboard and persists modeler changes to `config/node_actions.json`.
- `docs/workflow_graph.mmd` captures the workflow as Mermaid.
- `data/sample_tickets.json` provides starter ticket examples.

## Next Build Steps

1. Replace the deterministic service functions with real agent implementations.
2. Add human approval interrupts before `accept` for candidate selection.
3. Add LangSmith tracing around each graph node.
4. Replace simulated execution with real S/4HANA OData, RFC, or SOAP calls.

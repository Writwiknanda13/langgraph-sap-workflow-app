const CORE_NODE_NAMES = [
  "intake",
  "dispose",
  "arbitrate",
  "resolve_sd",
  "resolve_mm",
  "resolve_pp",
  "resolve_fico",
  "accept",
  "bundle",
  "execute",
  "learn",
];

const STORAGE_KEY = "sap-langgraph-node-actions";

const fallbackConfig = {
  custom_nodes: [],
  nodes: Object.fromEntries(CORE_NODE_NAMES.map((name) => [name, { tasks: [], actions: [] }])),
};

let config = structuredClone(fallbackConfig);
let selectedNode = "intake";

const nodeTitle = document.getElementById("nodeTitle");
const nodeMeta = document.getElementById("nodeMeta");
const tasksInput = document.getElementById("tasksInput");
const actionsInput = document.getElementById("actionsInput");
const statusBox = document.getElementById("status");
const customNodesBox = document.getElementById("customNodes");
const deleteNodeBtn = document.getElementById("deleteNodeBtn");
const actionType = document.getElementById("actionType");
const actionMessage = document.getElementById("actionMessage");
const actionField = document.getElementById("actionField");
const actionValue = document.getElementById("actionValue");
const demoTicketSelect = document.getElementById("demoTicketSelect");
const capabilityCards = document.getElementById("capabilityCards");
const eventStream = document.getElementById("eventStream");
const checkpointTimeline = document.getElementById("checkpointTimeline");
const resolutionSummary = document.getElementById("resolutionSummary");

let demoTickets = [];

function setStatus(message, isError = false) {
  statusBox.textContent = message;
  statusBox.style.background = isError ? "#fef2f2" : "#ecfdf5";
  statusBox.style.borderColor = isError ? "#fecaca" : "#a7f3d0";
  statusBox.style.color = isError ? "#991b1b" : "#065f46";
}

function ensureNode(name) {
  config.nodes ||= {};
  config.custom_nodes ||= [];
  config.nodes[name] ||= { tasks: [], actions: [] };
  config.nodes[name].tasks ||= [];
  config.nodes[name].actions ||= [];
  return config.nodes[name];
}

function allNodeNames() {
  return [...CORE_NODE_NAMES, ...config.custom_nodes.map((node) => node.id)];
}

function customNodeMeta(name) {
  return config.custom_nodes.find((node) => node.id === name);
}

async function loadInitialConfig() {
  const saved = localStorage.getItem(STORAGE_KEY);
  if (saved) {
    config = JSON.parse(saved);
    setStatus("Loaded workflow edits from browser storage.");
    return;
  }

  try {
    const response = await fetch("/api/config", { cache: "no-store" });
    if (response.ok) {
      config = await response.json();
      setStatus("Loaded persisted project config.");
      return;
    }
  } catch {
    // Static/file mode falls back to loading the JSON file directly.
  }

  try {
    const response = await fetch("../config/node_actions.json", { cache: "no-store" });
    if (response.ok) {
      config = await response.json();
      setStatus("Loaded config/node_actions.json.");
      return;
    }
  } catch {
    // Opening index.html directly can block fetch; the fallback still works.
  }

  config = structuredClone(fallbackConfig);
  setStatus("Started with an empty editable workflow config.");
}

function saveToStorage() {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(config));
  updateNodeBadges();
}

function renderNode(name) {
  selectedNode = name;
  const nodeConfig = ensureNode(name);
  const customMeta = customNodeMeta(name);
  nodeTitle.textContent = name;
  nodeMeta.textContent = customMeta
    ? `Custom node: ${customMeta.label || name} | after ${customMeta.after}`
    : "Core LangGraph node";
  deleteNodeBtn.hidden = !customMeta;
  tasksInput.value = nodeConfig.tasks.join("\n");
  actionsInput.value = JSON.stringify(nodeConfig.actions, null, 2);

  document.querySelectorAll(".node").forEach((node) => {
    node.classList.toggle("active", node.dataset.node === name);
  });
}

function updateSelectedNodeFromInputs() {
  const nodeConfig = ensureNode(selectedNode);
  nodeConfig.tasks = tasksInput.value
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);

  try {
    const parsedActions = JSON.parse(actionsInput.value || "[]");
    if (!Array.isArray(parsedActions)) {
      throw new Error("Actions must be a JSON array.");
    }
    nodeConfig.actions = parsedActions;
    saveToStorage();
    setStatus(`Saved edits for ${selectedNode}.`);
  } catch (error) {
    setStatus(error.message, true);
  }
}

function updateNodeBadges() {
  document.querySelectorAll(".node").forEach((node) => {
    const nodeConfig = ensureNode(node.dataset.node);
    const hasConfig = nodeConfig.tasks.length > 0 || nodeConfig.actions.length > 0;
    node.classList.toggle("hasConfig", hasConfig);
  });
}

function renderCustomNodes() {
  customNodesBox.innerHTML = "";
  config.custom_nodes ||= [];

  if (config.custom_nodes.length === 0) {
    customNodesBox.innerHTML = '<p class="hint">No custom nodes yet. Use Add Node.</p>';
    return;
  }

  for (const customNode of config.custom_nodes) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "node custom";
    button.dataset.node = customNode.id;
    button.textContent = `${customNode.label || customNode.id} after ${customNode.after}`;
    button.addEventListener("click", () => {
      updateSelectedNodeFromInputs();
      renderNode(customNode.id);
      updateNodeBadges();
    });
    customNodesBox.appendChild(button);
  }
}

function exportConfig() {
  updateSelectedNodeFromInputs();
  const blob = new Blob([JSON.stringify(config, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "node_actions.json";
  link.click();
  URL.revokeObjectURL(url);
  setStatus("Exported node_actions.json. Put it in config/ to affect Python runs.");
}

async function persistProjectConfig() {
  updateSelectedNodeFromInputs();
  saveToStorage();

  const response = await fetch("/api/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(config),
  });
  const result = await response.json();
  if (!response.ok || !result.saved) {
    throw new Error(result.error || "Project persistence failed.");
  }
  setStatus("Persisted changes to config/node_actions.json.");
}

async function saveConfigAs() {
  updateSelectedNodeFromInputs();
  const text = JSON.stringify(config, null, 2);

  if ("showSaveFilePicker" in window) {
    const handle = await window.showSaveFilePicker({
      suggestedName: "node_actions.json",
      types: [{ description: "JSON", accept: { "application/json": [".json"] } }],
    });
    const writable = await handle.createWritable();
    await writable.write(text);
    await writable.close();
    setStatus("Saved node_actions.json.");
    return;
  }

  await navigator.clipboard.writeText(text);
  setStatus("Browser cannot save files directly here, so JSON was copied to clipboard.");
}

function resetConfig() {
  localStorage.removeItem(STORAGE_KEY);
  config = structuredClone(fallbackConfig);
  renderCustomNodes();
  renderNode("intake");
  updateNodeBadges();
  setStatus("Reset local workflow edits.");
}

function importConfig(file) {
  const reader = new FileReader();
  reader.onload = () => {
    try {
      config = JSON.parse(reader.result);
      CORE_NODE_NAMES.forEach(ensureNode);
      config.custom_nodes ||= [];
      config.custom_nodes.forEach((node) => ensureNode(node.id));
      saveToStorage();
      renderCustomNodes();
      renderNode(selectedNode);
      setStatus(`Imported ${file.name}.`);
    } catch (error) {
      setStatus(`Import failed: ${error.message}`, true);
    }
  };
  reader.readAsText(file);
}

function normalizeNodeId(label) {
  return label
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
}

function addCustomNode() {
  updateSelectedNodeFromInputs();
  const label = prompt("Custom node label, for example Tax Review Gate");
  if (!label) return;

  const id = normalizeNodeId(label);
  if (!id) {
    setStatus("Custom node needs at least one letter or number.", true);
    return;
  }
  if (allNodeNames().includes(id)) {
    setStatus(`Node ${id} already exists.`, true);
    return;
  }

  const after = prompt(`Run this custom node after which node?\n${allNodeNames().join(", ")}`, selectedNode);
  if (!after || !allNodeNames().includes(after)) {
    setStatus("Custom node was not added because the attachment node is invalid.", true);
    return;
  }

  config.custom_nodes.push({ id, label, after });
  config.nodes[id] = {
    tasks: [`Tune agent behavior after ${after}.`],
    actions: [{ type: "add_log", message: `${label} custom node executed` }],
  };
  saveToStorage();
  renderCustomNodes();
  renderNode(id);
  updateNodeBadges();
  setStatus(`Added custom node ${id}. Export JSON to persist it for Python runs.`);
}

function deleteSelectedCustomNode() {
  const meta = customNodeMeta(selectedNode);
  if (!meta) return;
  if (!confirm(`Delete custom node ${selectedNode}?`)) return;

  config.custom_nodes = config.custom_nodes.filter((node) => node.id !== selectedNode);
  delete config.nodes[selectedNode];
  selectedNode = "intake";
  saveToStorage();
  renderCustomNodes();
  renderNode(selectedNode);
  updateNodeBadges();
  setStatus(`Deleted custom node ${meta.id}.`);
}

function addActionFromBuilder() {
  const nodeConfig = ensureNode(selectedNode);
  const type = actionType.value;
  const message = actionMessage.value.trim();
  const field = actionField.value.trim();
  const value = actionValue.value.trim();
  const action = { type };

  if (type === "add_log") {
    action.message = message || "manual action added from visual editor";
  }
  if (type === "require_manual_review") {
    action.message = message || "manual review required";
    if (field && value) {
      action.when = { field, equals: value };
    }
  }
  if (type === "set_state") {
    if (!field) {
      setStatus("set_state actions require a State Field.", true);
      return;
    }
    action.field = field;
    action.value = value;
  }

  nodeConfig.actions.push(action);
  actionsInput.value = JSON.stringify(nodeConfig.actions, null, 2);
  actionMessage.value = "";
  actionField.value = "";
  actionValue.value = "";
  saveToStorage();
  updateNodeBadges();
  setStatus(`Added ${type} action to ${selectedNode}.`);
}

async function loadDemoTickets() {
  try {
    const response = await fetch("/api/demo/tickets", { cache: "no-store" });
    if (!response.ok) return;
    const payload = await response.json();
    demoTickets = payload.tickets || [];
    demoTicketSelect.innerHTML = "";
    for (const [index, ticket] of demoTickets.entries()) {
      const option = document.createElement("option");
      option.value = String(index);
      option.textContent = `${ticket.priority || "P3"} | ${ticket.title}`;
      demoTicketSelect.appendChild(option);
    }
  } catch {
    demoTicketSelect.innerHTML = '<option>Start with python -m app.modeler_server</option>';
  }
}

function renderCapabilityCards(capabilities) {
  const labels = {
    persistence: "Persistence",
    fault_tolerance: "Fault Tolerance",
    event_streaming: "Event Streaming",
    checkpoints: "Checkpoints",
    time_travel: "Time Travel",
  };
  capabilityCards.innerHTML = Object.entries(labels)
    .map(([key, label]) => {
      const cap = capabilities[key] || {};
      const detail = cap.count ? `${cap.count} checkpoints` : cap.events ? `${cap.events} events` : cap.durable === false ? "in-memory" : "enabled";
      return `
        <div class="capabilityCard ${cap.enabled ? "enabled" : ""}">
          <strong>${label}</strong>
          <p class="hint">${detail}</p>
          <p class="hint">${cap.description || ""}</p>
        </div>
      `;
    })
    .join("");
}

function renderEvents(events) {
  document.querySelectorAll(".node").forEach((node) => node.classList.remove("streamed"));
  eventStream.innerHTML = events
    .map((event) => {
      const node = document.querySelector(`[data-node="${event.node}"]`);
      if (node) node.classList.add("streamed");
      return `<div class="eventPill"><span>${event.node}</span><strong>${event.status}</strong></div>`;
    })
    .join("");
}

function renderCheckpoints(checkpoints) {
  checkpointTimeline.innerHTML = checkpoints
    .map((checkpoint, index) => {
      const next = checkpoint.next.join(", ");
      return `
        <div class="checkpointItem">
          <div>
            <strong>${index + 1}. ${checkpoint.status}</strong>
            <p class="hint">next: ${next}</p>
          </div>
          <code>${checkpoint.checkpoint_id.slice(0, 8)}</code>
        </div>
      `;
    })
    .join("");
}

function renderResolution(payload) {
  const final = payload.final || {};
  const report = final.execution_report || {};
  resolutionSummary.innerHTML = `
    <p><strong>${final.ticket_ref || payload.thread_id}</strong></p>
    <p>Queue: <strong>${final.queue || "n/a"}</strong></p>
    <p>Status: <strong>${final.status || "n/a"}</strong></p>
    <p>Accepted: <strong>${final.accepted_candidate_id || "n/a"}</strong></p>
    <p>Bundle: <strong>${final.bundle?.bundle_id || "n/a"}</strong></p>
    <p>Execution session: <strong>${report.session_id || "n/a"}</strong></p>
    <p>Test passed: <strong>${final.test_passed ? "yes" : "no"}</strong></p>
  `;
}

async function runCapabilityDemo() {
  const ticket = demoTickets[Number(demoTicketSelect.value)] || demoTickets[0];
  if (!ticket) {
    setStatus("No demo tickets loaded. Start the persistent modeler server.", true);
    return;
  }

  setStatus("Running LangGraph capability demo...");
  const response = await fetch("/api/demo/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ticket }),
  });
  const payload = await response.json();
  if (!response.ok) {
    throw new Error(payload.error || "Capability demo failed.");
  }

  renderCapabilityCards(payload.capabilities || {});
  renderEvents(payload.events || []);
  renderCheckpoints(payload.checkpoints || []);
  renderResolution(payload);
  setStatus(`Capability demo complete for ${payload.final?.ticket_ref || payload.thread_id}.`);
}

document.querySelectorAll(".node").forEach((node) => {
  node.addEventListener("click", () => {
    updateSelectedNodeFromInputs();
    renderNode(node.dataset.node);
  });
});

tasksInput.addEventListener("input", updateSelectedNodeFromInputs);
actionsInput.addEventListener("input", updateSelectedNodeFromInputs);
document.getElementById("addNodeBtn").addEventListener("click", addCustomNode);
deleteNodeBtn.addEventListener("click", deleteSelectedCustomNode);
document.getElementById("addActionBtn").addEventListener("click", addActionFromBuilder);
document.getElementById("persistBtn").addEventListener("click", () =>
  persistProjectConfig().catch((error) => setStatus(`${error.message} Start with: python -m app.modeler_server`, true))
);
document.getElementById("exportBtn").addEventListener("click", exportConfig);
document.getElementById("saveBtn").addEventListener("click", () => saveConfigAs().catch((error) => setStatus(error.message, true)));
document.getElementById("resetBtn").addEventListener("click", resetConfig);
document.getElementById("runDemoBtn").addEventListener("click", () =>
  runCapabilityDemo().catch((error) => setStatus(`${error.message} Start with: python -m app.modeler_server`, true))
);
document.getElementById("importInput").addEventListener("change", (event) => {
  const [file] = event.target.files;
  if (file) importConfig(file);
});

loadInitialConfig().then(() => {
  CORE_NODE_NAMES.forEach(ensureNode);
  config.custom_nodes ||= [];
  config.custom_nodes.forEach((node) => ensureNode(node.id));
  renderCustomNodes();
  renderNode(selectedNode);
  updateNodeBadges();
  loadDemoTickets();
});

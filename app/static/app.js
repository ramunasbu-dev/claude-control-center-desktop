const state = {
  workers: [],
  tasks: [],
  counts: {},
  selectedWorkers: new Set(["researcher"]),
  activeTask: null,
};

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];

const statusLabels = {
  queued: "EilÄje",
  running: "Vykdoma",
  completed: "Baigta",
  failed: "Klaida",
  cancelled: "AtÅ¡aukta",
};

async function api(path, options = {}) {
  const response = await fetch(path, {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (response.status === 401) {
    location.href = "/login";
    throw new Error("Sesija baigÄsi");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || `HTTP ${response.status}`);
  return data;
}

function formatDate(value) {
  if (!value) return "â";
  return new Intl.DateTimeFormat("lt-LT", {
    month: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
  }).format(new Date(value));
}

function workerName(id) {
  return state.workers.find((worker) => worker.id === id)?.name || id;
}

function resultText(task) {
  if (task.error_text) return `Klaida\n\n${task.error_text}`;
  const data = task.result;
  if (!data) return "Rezultato dar nÄra.";
  const arrays = [data.results, data.worker_results].find(Array.isArray);
  if (arrays) {
    const parts = arrays.map((item) => {
      const name = item.worker || item.role || task.worker;
      const content = item.content || item.output || item.result || item.text;
      return content ? `${workerName(name)}\n${content}` : JSON.stringify(item, null, 2);
    });
    return parts.join("\n\nââââââââââ\n\n");
  }
  const direct = data.content || data.output || data.text || data.answer;
  return typeof direct === "string" ? direct : JSON.stringify(data, null, 2);
}

function showToast(message) {
  const toast = $("#toast");
  toast.textContent = message;
  toast.classList.add("show");
  clearTimeout(showToast.timer);
  showToast.timer = setTimeout(() => toast.classList.remove("show"), 2600);
}

function showView(id) {
  $$(".view").forEach((view) => view.classList.toggle("active-view", view.id === id));
  $$(".nav-item[data-target]").forEach((item) => item.classList.toggle("active", item.dataset.target === id));
  if (id === "results") renderResults();
}

function renderWorkers() {
  const grid = $("#worker-grid");
  grid.replaceChildren();
  state.workers.forEach((worker) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `worker-card${state.selectedWorkers.has(worker.id) ? " selected" : ""}`;
    button.setAttribute("aria-pressed", state.selectedWorkers.has(worker.id));
    const icon = document.createElement("span"); icon.className = "worker-icon"; icon.textContent = worker.icon;
    const name = document.createElement("strong"); name.textContent = worker.name;
    const description = document.createElement("small"); description.textContent = worker.description;
    const check = document.createElement("span"); check.className = "check"; check.textContent = "â";
    button.append(icon, name, description, check);
    button.addEventListener("click", () => {
      if (state.selectedWorkers.has(worker.id)) state.selectedWorkers.delete(worker.id);
      else state.selectedWorkers.add(worker.id);
      renderWorkers();
    });
    grid.append(button);
  });
  $("#selection-count").textContent = `Pasirinkta: ${state.selectedWorkers.size}`;
}

function activityItem(task) {
  const row = document.createElement("div"); row.className = "activity-item";
  const dot = document.createElement("span"); dot.className = `activity-dot ${task.status}`;
  const button = document.createElement("button");
  const title = document.createElement("strong"); title.textContent = task.title;
  const meta = document.createElement("small"); meta.textContent = `${workerName(task.worker)} Â· ${statusLabels[task.status] || task.status}`;
  button.append(title, meta);
  button.addEventListener("click", () => openTask(task.id));
  const time = document.createElement("time"); time.textContent = formatDate(task.created_at);
  row.append(dot, button, time);
  return row;
}

function renderActivity() {
  const list = $("#activity-list"); list.replaceChildren();
  const tasks = state.tasks.slice(0, 8);
  if (!tasks.length) {
    const empty = document.createElement("div"); empty.className = "empty-state"; empty.textContent = "UÅ¾duoÄiÅ³ dar nÄra.";
    list.append(empty); return;
  }
  tasks.forEach((task) => list.append(activityItem(task)));
}

function renderCounts() {
  ["running", "queued", "completed", "failed"].forEach((key) => {
    $(`#count-${key}`).textContent = state.counts[key] || 0;
  });
}

function renderTasksTable() {
  const body = $("#tasks-table"); body.replaceChildren();
  const filter = $("#task-filter").value;
  const tasks = filter ? state.tasks.filter((task) => task.status === filter) : state.tasks;
  if (!tasks.length) {
    const row = document.createElement("tr"); const cell = document.createElement("td");
    cell.colSpan = 5; cell.className = "empty-state"; cell.textContent = "Å ioje grupÄje uÅ¾duoÄiÅ³ nÄra.";
    row.append(cell); body.append(row); return;
  }
  tasks.forEach((task) => {
    const row = document.createElement("tr");
    const nameCell = document.createElement("td");
    const strong = document.createElement("strong"); strong.textContent = task.title;
    const preview = document.createElement("small"); preview.textContent = task.prompt;
    nameCell.append(strong, preview);
    const workerCell = document.createElement("td"); workerCell.textContent = workerName(task.worker);
    const statusCell = document.createElement("td");
    const badge = document.createElement("span"); badge.className = `status-badge ${task.status}`; badge.textContent = statusLabels[task.status] || task.status;
    statusCell.append(badge);
    const dateCell = document.createElement("td"); dateCell.textContent = formatDate(task.created_at);
    const actionCell = document.createElement("td");
    const action = document.createElement("button"); action.className = "table-action"; action.textContent = "Atidaryti";
    action.addEventListener("click", () => openTask(task.id)); actionCell.append(action);
    row.append(nameCell, workerCell, statusCell, dateCell, actionCell); body.append(row);
  });
}

function renderResults() {
  const grid = $("#results-grid"); grid.replaceChildren();
  const tasks = state.tasks.filter((task) => task.status === "completed");
  if (!tasks.length) {
    const empty = document.createElement("div"); empty.className = "panel empty-state"; empty.textContent = "BaigtÅ³ darbÅ³ dar nÄra.";
    grid.append(empty); return;
  }
  tasks.forEach((task) => {
    const card = document.createElement("article"); card.className = "result-card";
    const worker = document.createElement("span"); worker.className = "result-worker"; worker.textContent = workerName(task.worker);
    const title = document.createElement("h3"); title.textContent = task.title;
    const preview = document.createElement("p"); preview.textContent = resultText(task);
    const footer = document.createElement("footer");
    const time = document.createElement("time"); time.textContent = formatDate(task.completed_at);
    const button = document.createElement("button"); button.className = "text-button"; button.textContent = "PerÅ¾iÅ«rÄti â";
    button.addEventListener("click", () => openTask(task.id)); footer.append(time, button);
    card.append(worker, title, preview, footer); grid.append(card);
  });
}

function renderAll() {
  renderCounts(); renderActivity(); renderTasksTable();
  if ($("#results").classList.contains("active-view")) renderResults();
}

async function refreshTasks() {
  try {
    const data = await api("/api/tasks?limit=200");
    state.tasks = data.tasks; state.counts = data.counts; renderAll();
  } catch (error) {
    console.error(error);
  }
}

async function checkSystem() {
  const dot = $("#service-dot"); const label = $("#service-label");
  try {
    const data = await api("/api/system");
    const online = data.orchestrator.status !== "unreachable";
    dot.className = `status-dot ${online ? "online" : "offline"}`;
    label.textContent = online ? "Prisijungta" : "Nepasiekiama";
  } catch {
    dot.className = "status-dot offline"; label.textContent = "Nepasiekiama";
  }
}

async function openTask(id) {
  try {
    const { task } = await api(`/api/tasks/${id}`);
    state.activeTask = task;
    $("#dialog-title").textContent = task.title;
    $("#dialog-meta").textContent = `${workerName(task.worker)} Â· ${statusLabels[task.status] || task.status} Â· ${formatDate(task.created_at)}`;
    $("#dialog-result").textContent = resultText(task);
    $("#download-txt").href = `/api/tasks/${id}/download?format=txt`;
    $("#download-json").href = `/api/tasks/${id}/download?format=json`;
    $("#cancel-task").hidden = !["queued", "running"].includes(task.status);
    $("#result-dialog").showModal();
  } catch (error) { showToast(error.message); }
}

async function submitTask(event) {
  event.preventDefault();
  const errorNode = $("#form-error"); errorNode.hidden = true;
  if (!state.selectedWorkers.size) {
    errorNode.textContent = "Pasirinkite bent vienÄ agentÄ."; errorNode.hidden = false; return;
  }
  const button = $("#submit-task"); button.disabled = true; button.textContent = "PaleidÅ¾iamaâ¦";
  try {
    const data = await api("/api/tasks", {
      method: "POST",
      body: JSON.stringify({
        title: $("#task-title").value.trim(),
        prompt: $("#task-prompt").value.trim(),
        workers: [...state.selectedWorkers],
      }),
    });
    $("#task-form").reset();
    state.selectedWorkers = new Set(["researcher"]); renderWorkers();
    showToast(`Paleista uÅ¾duoÄiÅ³: ${data.created}`);
    await refreshTasks();
  } catch (error) {
    errorNode.textContent = error.message; errorNode.hidden = false;
  } finally {
    button.disabled = false; button.textContent = "Paleisti uÅ¾duotÄ¯ â";
  }
}

async function initialize() {
  try {
    const workersData = await api("/api/workers"); state.workers = workersData.workers; renderWorkers();
    await Promise.all([refreshTasks(), checkSystem()]);
  } catch (error) { showToast(error.message); }

  $$("[data-target]").forEach((button) => button.addEventListener("click", () => showView(button.dataset.target)));
  $("#new-task-shortcut").addEventListener("click", () => { showView("dashboard"); $("#task-title").focus(); });
  $("#clear-workers").addEventListener("click", () => { state.selectedWorkers.clear(); renderWorkers(); });
  $("#task-filter").addEventListener("change", renderTasksTable);
  $("#task-form").addEventListener("submit", submitTask);
  $("#task-form").addEventListener("keydown", (event) => {
    if (event.ctrlKey && event.key === "Enter") $("#task-form").requestSubmit();
  });
  $("#dialog-close").addEventListener("click", () => $("#result-dialog").close());
  $("#copy-result").addEventListener("click", async () => {
    await navigator.clipboard.writeText($("#dialog-result").textContent); showToast("Rezultatas nukopijuotas");
  });
  $("#cancel-task").addEventListener("click", async () => {
    if (!state.activeTask) return;
    await api(`/api/tasks/${state.activeTask.id}/cancel`, { method: "POST", body: "{}" });
    $("#result-dialog").close(); showToast("AtÅ¡aukimas uÅ¾registruotas"); await refreshTasks();
  });

  setInterval(() => { if (!document.hidden) refreshTasks(); }, 3000);
  setInterval(() => { if (!document.hidden) checkSystem(); }, 30000);
}

document.addEventListener("DOMContentLoaded", initialize);

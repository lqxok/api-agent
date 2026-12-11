"use strict";

const byId = (id) => document.getElementById(id);
const write = (id, value) => { byId(id).textContent = value; };

async function api(path, body) {
  const response = await fetch(path, body === undefined ? {} : {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.message || data.error || "Request failed.");
  return data;
}

function details(title, data) {
  const detail = document.createElement("details");
  const label = document.createElement("summary");
  label.textContent = title;
  const pre = document.createElement("pre");
  pre.textContent = JSON.stringify(data, null, 2);
  detail.append(label, pre);
  return detail;
}

async function refresh() {
  const [health, sources, tools] = await Promise.all([
    api("/health"), api("/api/sources"), api("/api/tools"),
  ]);
  write("status", health.model_configured ? "Model ready" : "Model setup required");
  byId("status").classList.toggle("ready", health.model_configured);
  byId("sources").replaceChildren(...sources.map((source) => {
    const row = document.createElement("li");
    const choice = document.createElement("label");
    const check = document.createElement("input");
    check.type = "checkbox";
    check.value = source.id;
    check.name = "source";
    check.checked = true;
    choice.append(check, document.createTextNode(" " + source.id));
    const count = document.createElement("span");
    count.textContent = String(source.tool_count);
    row.append(choice, count);
    return row;
  }));
  byId("tools").replaceChildren(...tools.map((tool) => details(tool.name, {
    description: tool.description, parameters: tool.parameters, compatible: tool.compatible,
  })));
}

byId("import-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = byId("import-button");
  button.disabled = true;
  write("import-status", "Importing source…");
  try {
    const file = byId("spec-file").files[0];
    if (!file || file.size > 10 * 1024 * 1024) throw new Error("Choose a file under 10 MiB.");
    const operations = byId("include").value.split(",").map((value) => value.trim()).filter(Boolean);
    const result = await api("/api/sources/import", {
      id: byId("source-id").value,
      document: await file.text(),
      base_url: byId("base-url").value || undefined,
      include: operations.length ? operations : undefined,
    });
    const message = result.changed
      ? "Imported " + result.tool_count + " tools."
      : "This source is already registered.";
    write("import-status", [message, ...result.warnings].join(" "));
    await refresh();
  } catch (error) {
    write("import-status", error.message);
  } finally {
    button.disabled = false;
  }
});

byId("run-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = byId("run-button");
  const answer = byId("answer");
  button.disabled = true;
  answer.hidden = true;
  write("run-status", "Running…");
  write("run-id", "");
  byId("trace").replaceChildren();
  byId("trace-empty").hidden = false;
  try {
    const sources = Array.from(document.querySelectorAll('[name="source"]:checked'), (input) => input.value);
    if (!sources.length) throw new Error("Select at least one source.");
    const result = await api("/api/runs", {task: byId("task").value, sources});
    if (result.answer_html) {
      // Only insert HTML from the server's Markdown sanitizer.
      answer.innerHTML = result.answer_html;
    } else {
      answer.textContent = result.answer || result.termination;
    }
    answer.hidden = false;
    write("run-status", result.termination + " · " + Math.round(result.latency_ms) + " ms");
    write("run-id", result.run_id);
    const events = await api("/api/runs/" + encodeURIComponent(result.run_id) + "/trace");
    byId("trace").replaceChildren(...events.map((item) => {
      const row = document.createElement("li");
      row.append(details([item.event_type, item.tool, item.status_code || item.error].filter(Boolean).join(" · "), item));
      return row;
    }));
    byId("trace-empty").hidden = true;
  } catch (error) {
    write("run-status", error.message);
  } finally {
    button.disabled = false;
  }
});

refresh().catch((error) => write("status", error.message));

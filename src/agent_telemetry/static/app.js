// Dashboard. All trace data comes from instrumented agents and may contain anything,
// including markup, so it is only ever inserted with textContent.
"use strict";

const state = { traces: new Map(), traceId: null, spanId: null };

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function formatSeconds(value) {
  return value === null || value === undefined ? "–" : `${value.toFixed(2)}s`;
}

function formatPayload(value) {
  if (value === null || value === undefined) return "–";
  return typeof value === "string" ? value : JSON.stringify(value, null, 2);
}

function worstVerdict(evals) {
  if (evals.some((e) => e.verdict === "fail")) return "fail";
  if (evals.some((e) => e.verdict === "warn")) return "warn";
  return evals.length ? "pass" : null;
}

// Depth-first order with depth, so children render under their parent.
function spanTree(records) {
  const byParent = new Map();
  const ids = new Set(records.map((r) => r.span.span_id));
  for (const record of records) {
    const parent = ids.has(record.span.parent_span_id) ? record.span.parent_span_id : null;
    if (!byParent.has(parent)) byParent.set(parent, []);
    byParent.get(parent).push(record);
  }
  for (const children of byParent.values()) {
    children.sort((a, b) => a.span.start_time - b.span.start_time);
  }
  const ordered = [];
  const visit = (parent, depth) => {
    for (const record of byParent.get(parent) || []) {
      ordered.push({ record, depth });
      visit(record.span.span_id, depth + 1);
    }
  };
  visit(null, 0);
  return ordered;
}

function renderTraceList() {
  const list = document.getElementById("trace-list");
  const traces = [...state.traces.values()].sort((a, b) => b.updated_at - a.updated_at);
  list.replaceChildren(
    ...traces.map((trace) => {
      const item = el("li", "trace-item");
      item.classList.toggle("active", trace.trace_id === state.traceId);
      if (trace.summary.failed_evals > 0) item.classList.add("has-failures");
      item.tabIndex = 0;
      item.append(
        el("div", "trace-item-title", trace.name),
        el("div", "trace-item-meta", `${trace.summary.span_count} spans · ${trace.summary.total_tokens} tokens`)
      );
      const select = () => selectTrace(trace.trace_id);
      item.addEventListener("click", select);
      item.addEventListener("keydown", (e) => e.key === "Enter" && select());
      return item;
    })
  );
}

function renderTrace() {
  const trace = state.traces.get(state.traceId);
  if (!trace) return;
  const { summary } = trace;
  document.getElementById("trace-title").textContent = trace.name;
  document.getElementById("stat-duration").textContent = formatSeconds(summary.duration_seconds);
  document.getElementById("stat-tokens").textContent = summary.total_tokens.toLocaleString();
  document.getElementById("stat-cost").textContent = `$${summary.total_cost_usd.toFixed(5)}`;
  const evalsStat = document.getElementById("stat-evals");
  evalsStat.textContent = String(summary.failed_evals);
  evalsStat.dataset.verdict = summary.failed_evals > 0 ? "fail" : "pass";

  const tree = document.getElementById("span-tree");
  tree.replaceChildren(
    ...spanTree(trace.spans).map(({ record, depth }) => {
      const { span } = record;
      const node = el("li", "span-node");
      node.style.marginLeft = `${depth * 20}px`;
      node.classList.toggle("active", span.span_id === state.spanId);
      node.tabIndex = 0;

      const header = el("div", "span-header");
      header.append(el("span", "span-name", span.name), el("span", `badge ${span.status}`, span.status));
      const verdict = worstVerdict(record.evals);
      if (verdict) header.append(el("span", `badge ${verdict}`, `evals: ${verdict}`));

      const duration = span.end_time ? span.end_time - span.start_time : null;
      const meta = el("div", "span-meta", `${span.kind} · ${formatSeconds(duration)} · ${span.input_tokens + span.output_tokens} tokens`);
      node.append(header, meta);
      const select = () => selectSpan(span.span_id);
      node.addEventListener("click", select);
      node.addEventListener("keydown", (e) => e.key === "Enter" && select());
      return node;
    })
  );
  renderSpanDetails();
}

function renderSpanDetails() {
  const container = document.getElementById("span-details");
  const trace = state.traces.get(state.traceId);
  const record = trace && trace.spans.find((r) => r.span.span_id === state.spanId);
  if (!record) {
    container.replaceChildren(el("p", "muted", "Select a span."));
    return;
  }
  const { span, evals, evaluated } = record;

  const evalSection = el("section", "detail-section");
  evalSection.append(el("h4", null, "Evaluations"));
  if (!evaluated) {
    evalSection.append(el("p", "muted", span.status === "running" ? "Runs when the span finishes." : "Evaluating…"));
  } else if (!evals.length) {
    evalSection.append(el("p", "muted", "No evaluators apply to this span."));
  } else {
    const list = el("ul", "eval-list");
    for (const result of evals) {
      const item = el("li", `eval ${result.verdict}`);
      const score = result.score === null ? "" : ` (${result.score})`;
      item.append(el("strong", null, `${result.evaluator}: ${result.verdict}${score}`));
      if (result.detail) item.append(el("div", "eval-detail", result.detail));
      list.append(item);
    }
    evalSection.append(list);
  }

  const section = (title, value) => {
    const node = el("section", "detail-section");
    node.append(el("h4", null, title), el("pre", "code", formatPayload(value)));
    return node;
  };

  const heading = el("div", "detail-heading");
  heading.append(el("h3", null, span.name), el("span", "muted", span.span_id));
  const parts = [heading, evalSection, section("Input", span.input), section("Output", span.output)];
  if (span.error) parts.push(section("Error", span.error));
  container.replaceChildren(...parts);
}

function selectTrace(traceId) {
  state.traceId = traceId;
  state.spanId = null;
  history.replaceState(null, "", `#${encodeURIComponent(traceId)}`);
  renderTraceList();
  renderTrace();
}

function selectSpan(spanId) {
  state.spanId = spanId;
  renderTrace();
}

function setConnection(stateName, label) {
  const node = document.getElementById("connection");
  node.dataset.state = stateName;
  node.textContent = label;
}

function connect(attempt = 0) {
  const protocol = location.protocol === "https:" ? "wss:" : "ws:";
  const socket = new WebSocket(`${protocol}//${location.host}/ws`);

  socket.addEventListener("open", () => {
    attempt = 0;
    setConnection("live", "Live");
  });

  socket.addEventListener("message", (event) => {
    const message = JSON.parse(event.data);
    const traces = message.type === "snapshot" ? message.data : [message.data];
    if (message.type === "snapshot") state.traces.clear();
    for (const trace of traces) state.traces.set(trace.trace_id, trace);
    const linked = decodeURIComponent(location.hash.slice(1));
    if (!state.traceId && state.traces.has(linked)) state.traceId = linked;
    renderTraceList();
    if (traces.some((t) => t.trace_id === state.traceId)) renderTrace();
  });

  socket.addEventListener("close", () => {
    const delay = Math.min(30000, 1000 * 2 ** attempt);
    setConnection("down", `Disconnected, retrying in ${Math.round(delay / 1000)}s`);
    setTimeout(() => connect(attempt + 1), delay);
  });
}

connect();

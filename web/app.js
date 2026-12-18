/* Repeat Never Twice — dashboard (vanilla JS, no external requests). */
(function () {
  "use strict";

  const ARM_INFO = {
    first_time:  { label: "First time (day 0)", sub: "handbook only → human escalation", cls: "warn" },
    with_memory: { label: "With Memory (Meko)", sub: "context_search → reuse approved card", cls: "good" },
    baseline:    { label: "Baseline — no Meko (8k)", sub: "archive stuffed into prompt", cls: "" },
    baseline_full: { label: "Baseline — no Meko (32k)", sub: "archive stuffed into prompt", cls: "" },
    baseline_4k: { label: "Baseline — no Meko (4k)", sub: "archive overflows → old fixes drop out", cls: "bad" }
  };
  const ARM_ORDER = ["first_time", "with_memory", "baseline", "baseline_full", "baseline_4k"];
  const STATUS_LABEL = { seed: "seed · approved", repeat: "repeat · solved", one_off: "one-off" };

  let DATA = null;
  let currentFilter = "all";
  let selectedTicket = null;
  let currentTab = "memory";

  const $ = (sel, el) => (el || document).querySelector(sel);
  const esc = (s) => String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  const num = (n) => (n == null ? "–" : Number(n).toLocaleString("en-US"));
  const pct = (x) => (x == null ? "–" : (x * 100).toFixed(x === 0 || x === 1 ? 0 : 1) + "%");

  async function boot() {
    const res = await fetch("data/data.json", { cache: "no-store" });
    DATA = await res.json();
    document.getElementById("dp-id").textContent = DATA.meta.datapack_id;
    renderKPIs();
    renderBenchmark();
    renderFilters();
    renderTickets();
    renderApproval();
    renderMeko();
    window.addEventListener("hashchange", highlightNav);
    highlightNav();
  }

  function highlightNav() {
    const id = (location.hash || "#overview").slice(1);
    document.querySelectorAll(".topbar nav a").forEach((a) => {
      a.style.color = a.getAttribute("href") === "#" + id ? "var(--text)" : "";
    });
  }

  /* ------------------------------------------------------------------ KPIs */
  function renderKPIs() {
    const A = DATA.benchmark.arms;
    const wm = A.with_memory, bl = A.baseline, b4 = A.baseline_4k, ft = A.first_time, bf = A.baseline_full;
    const tokenSaving = 1 - wm.avg_total_tokens / bl.avg_total_tokens;
    const tokenSaving32 = bf ? 1 - wm.avg_total_tokens / bf.avg_total_tokens : null;
    const latencySaving = 1 - wm.avg_est_model_ms / bl.avg_est_model_ms;
    const counts = DATA.meko.counts;
    const cards = [
      {
        value: num(Math.round(wm.avg_total_tokens)),
        label: "tokens / repeat ticket (With Memory)",
        delta: `−${(tokenSaving * 100).toFixed(1)}% vs ${num(Math.round(bl.avg_total_tokens))} baseline`,
        cls: ""
      },
      {
        value: wm.avg_steps.toFixed(1),
        label: "steps / repeat ticket",
        delta: `first time needed ${ft.avg_steps.toFixed(1)} incl. ${ft.avg_human_steps} human review`,
        cls: "warn"
      },
      {
        value: pct(wm.accuracy),
        label: "autonomous accuracy (12 repeats)",
        delta: `day-0 without a card: ${pct(ft.accuracy)} → human`,
        cls: "warn"
      },
      {
        value: (wm.avg_est_model_ms / 1000).toFixed(1) + " s",
        label: "est. model latency / ticket",
        delta: `−${(latencySaving * 100).toFixed(0)}% vs ${(bl.avg_est_model_ms / 1000).toFixed(0)} s baseline`,
        cls: ""
      },
      {
        value: num(counts.collective_memory_count || 12) + " + " + num(counts.knowledge_base_file_count || 13),
        label: "collective memories + KB docs in Meko",
        delta: `${DATA.dataset.tickets} tickets → ${DATA.dataset.repeats} recurring root causes`,
        cls: ""
      }
    ];
    const box = $("#kpis");
    box.innerHTML = cards.map((c) =>
      `<div class="kpi"><div class="value">${c.value}</div><div class="label">${esc(c.label)}</div>
       <div class="delta ${c.cls}">${esc(c.delta)}</div></div>`).join("");

    $("#headline-callout").innerHTML =
      `<b>With Memory</b> solved all ${wm.runs} repeat tickets autonomously in <b>${num(Math.round(wm.avg_total_tokens))} tokens</b> per ticket — ` +
      `<b>${(tokenSaving * 100).toFixed(1)}% fewer tokens</b> than stuffing the archive into an 8k prompt (${num(Math.round(bl.avg_total_tokens))})` +
      (tokenSaving32 ? ` and <b>${(tokenSaving32 * 100).toFixed(1)}%</b> fewer than the 32k-window baseline` : "") +
      `. Shrink the window to 4k and the old fixes fall out of the prompt: accuracy drops to <b>${pct(b4.accuracy)}</b>.`;
  }

  /* ------------------------------------------------------------- benchmark */
  function renderBenchmark() {
    const A = DATA.benchmark.arms;
    const maxTok = Math.max(...ARM_ORDER.map((k) => (A[k] ? A[k].avg_total_tokens : 0)));
    $("#token-bars").innerHTML = ARM_ORDER.filter((k) => A[k]).map((k) => {
      const a = A[k], info = ARM_INFO[k];
      const w = Math.max(1.5, (a.avg_total_tokens / maxTok) * 100);
      return `<div class="bar-row">
        <div class="bar-label">${esc(info.label)}<small>${esc(info.sub)}</small></div>
        <div class="bar-track"><div class="bar-fill ${info.cls}" style="width:${w.toFixed(1)}%"></div></div>
        <div class="bar-value"><b>${num(Math.round(a.avg_total_tokens))}</b> tok · acc ${pct(a.accuracy)}</div>
      </div>`;
    }).join("");

    const cols = [
      ["Arm", null], ["Runs", "num"], ["In tok", "num"], ["Out tok", "num"], ["Total tok", "num"],
      ["LLM", "num"], ["Tools", "num"], ["Steps", "num"], ["Human", "num"],
      ["Auto acc.", "num"], ["Solved", "num"], ["Est. model ms", "num"]
    ];
    let html = "<thead><tr>" + cols.map(([c, k]) => `<th class="${k || ""}">${c}</th>`).join("") + "</tr></thead><tbody>";
    ARM_ORDER.filter((k) => A[k]).forEach((k) => {
      const a = A[k], info = ARM_INFO[k];
      html += `<tr class="${k === "with_memory" ? "is-memory" : ""}">
        <td>${esc(info.label)}</td><td class="num">${a.runs}</td>
        <td class="num">${num(Math.round(a.avg_input_tokens))}</td>
        <td class="num">${num(Math.round(a.avg_output_tokens))}</td>
        <td class="num"><b>${num(Math.round(a.avg_total_tokens))}</b></td>
        <td class="num">${a.avg_llm_calls.toFixed(2)}</td><td class="num">${a.avg_tool_calls.toFixed(2)}</td>
        <td class="num">${a.avg_steps.toFixed(2)}</td><td class="num">${a.avg_human_steps.toFixed(1)}</td>
        <td class="num">${pct(a.accuracy)}</td><td class="num">${pct(a.solved_autonomously)}</td>
        <td class="num">${num(Math.round(a.avg_est_model_ms))}</td></tr>`;
    });
    html += "</tbody>";
    $("#bench-table").innerHTML = html;
    $("#bench-notes").textContent =
      "Tokens: deterministic proxy tokenizer over the exact prompt + completion text. " +
      "Wall-clock timing is in results/benchmark.md (the memory arm includes the real Meko round-trip). " +
      "est. model ms = input/150 + output/60 tokens per second for a hosted model.";
  }

  /* --------------------------------------------------------------- tickets */
  function renderFilters() {
    const t = DATA.tickets;
    const n = (s) => t.filter((x) => s === "all" || x.status === s).length;
    const chips = [
      ["all", "All", n("all")], ["seed", "Seeds · approved", n("seed")],
      ["repeat", "Repeats · solved", n("repeat")], ["one_off", "One-off", n("one_off")]
    ];
    $("#ticket-filters").innerHTML = chips.map(([k, label, c]) =>
      `<button class="chip ${k === currentFilter ? "active" : ""}" data-filter="${k}">${label}<span class="n">${c}</span></button>`).join("") +
      `<input class="search" id="ticket-search" placeholder="Search title, code, root cause…">`;
    document.querySelectorAll("#ticket-filters .chip").forEach((b) => b.addEventListener("click", () => {
      currentFilter = b.dataset.filter;
      renderFilters(); renderTickets();
    }));
    const s = $("#ticket-search");
    if (s) s.addEventListener("input", () => renderTickets(s.value.trim().toLowerCase()));
  }

  function renderTickets(q) {
    q = q || "";
    const rows = DATA.tickets.filter((t) =>
      (currentFilter === "all" || t.status === currentFilter) &&
      (!q || [t.id, t.title, t.body, t.resolution_code, t.root_cause, t.root_cause_name, t.category]
        .join(" ").toLowerCase().includes(q)));
    let html = `<thead><tr><th>Ticket</th><th>Category</th><th>Inquiry</th><th>Root cause</th>
      <th>Status</th><th>Resolution</th><th class="num">Tokens</th><th>Outcome</th></tr></thead><tbody>`;
    rows.forEach((t) => {
      const tr = t.trace;
      const tok = tr ? num(Math.round(tr.input_tokens + tr.output_tokens)) : "–";
      const outcome = tr ? (tr.correct ? `<span class="ok">${esc(tr.outcome)}</span>` : `<span class="no">${esc(tr.outcome)}</span>`) : `<span class="cat">not benchmarked</span>`;
      html += `<tr data-id="${t.id}" class="${selectedTicket === t.id ? "selected" : ""}">
        <td><span class="tid">${t.id}</span><div class="tsub">${esc(t.created_at.slice(0, 10))} · ${esc(t.channel)}</div></td>
        <td><span class="cat">${esc(t.category)}</span></td>
        <td><div class="tt">${esc(t.title)}</div></td>
        <td><span class="cat">${esc(t.root_cause)}</span><div class="tsub">${esc(t.root_cause_name)}</div></td>
        <td><span class="pill p-${t.status === "one_off" ? "oneoff" : t.status}">${esc(STATUS_LABEL[t.status])}</span></td>
        <td><span class="mono" style="font-size:11.5px;color:#9db9ff">${esc(t.resolution_code)}</span></td>
        <td class="num">${tok}</td><td>${outcome}</td></tr>`;
    });
    html += "</tbody>";
    $("#ticket-table").innerHTML = html;
    document.querySelectorAll("#ticket-table tbody tr").forEach((tr) => tr.addEventListener("click", () => {
      selectedTicket = tr.dataset.id;
      currentTab = "memory";
      renderTickets(q);
      renderTrace(tr.dataset.id);
    }));
  }

  function stepHtml(s, i) {
    const agent = esc((s.agent || "").replace("human_support_lead", "human"));
    const tok = s.kind === "llm" ? `in ${num(s.input_tokens)} · out ${num(s.output_tokens)}` :
      (s.kind === "tool" ? `${Math.round(s.duration_ms)} ms` : "human");
    let detail = "";
    const d = s.detail || {};
    if (s.kind === "tool") {
      if (d.match_quality !== undefined) {
        detail = `band <b>${esc(d.match_quality)}</b> · kb hits ${d.knowledge_base_hits} · memory ${d.memory_hits} · conv ${d.conversation_hits}` +
          (d.token_savings ? ` · Meko token_savings ≈ ${num(d.token_savings)}` : "");
      } else if (d.included_tickets !== undefined) {
        detail = `archive entries fitted ${d.included_tickets}, dropped ${d.dropped_tickets}`;
      }
    } else if (s.kind === "human") {
      detail = `approved <span class="mono">${esc(d.resolution_code || "")}</span> → filed as <span class="mono">${esc(d.filed_as || "")}</span>`;
    } else if (d.output) {
      const o = d.output;
      if (o.verdict) detail = `verdict <b>${esc(o.verdict)}</b> — ${esc(o.reason || "")}`;
      else if (o.resolution_code !== undefined) detail = o.resolution_code
        ? `reused <span class="mono">${esc(o.resolution_code)}</span> from <span class="mono">${esc(o.cited_ticket || "?")}</span> (match ${o.match_score})`
        : "no approved card matched → holding reply";
    }
    const out = s.kind === "llm" && d.output ? `<details><summary>model output</summary><pre>${esc(JSON.stringify(d.output, null, 2))}</pre></details>` : "";
    return `<div class="step k-${s.kind}" data-step="${i}">
      <div class="dot">${s.kind === "llm" ? "AI" : s.kind === "tool" ? "⚙" : "H"}</div>
      <div class="step-card">
        <div class="step-title"><div class="step-name"><span class="agent">${agent}</span>${esc(s.name)}</div>
        <div class="step-tok">${tok}</div></div>
        ${detail ? `<div class="step-detail">${detail}</div>` : ""}
        ${out}
      </div></div>`;
  }

  function traceHtml(t, run) {
    if (!run) return "<p class='fineprint'>No trace for this arm.</p>";
    const totals = `<div class="trace-totals">
        <div class="tot">in <b>${num(run.input_tokens)}</b> tok</div>
        <div class="tot">out <b>${num(run.output_tokens)}</b> tok</div>
        <div class="tot">steps <b>${run.steps.length}</b></div>
        <div class="tot">LLM <b>${run.llm_calls}</b> · tools <b>${run.tool_calls}</b> · human <b>${run.human_steps}</b></div>
        <div class="tot">wall <b>${Math.round(run.wall_ms)}</b> ms</div>
        <div class="tot">outcome <b class="${run.correct ? "ok" : "no"}">${esc(run.outcome)}</b></div>
      </div>`;
    const ret = run.retrieval || {};
    let retHtml = "";
    if (ret.match_quality !== undefined) {
      retHtml = `<p class="fineprint">Meko context_search · band <b>${esc(ret.match_quality)}</b> · kb hits ${ret.knowledge_base_hits}, memory ${ret.memory_hits}, conversation ${ret.conversation_hits}` +
        (ret.top_distance != null ? ` · top distance ${ret.top_distance}` : "") +
        (ret.token_savings ? ` · token_savings ${num(ret.token_savings)}` : "") +
        (ret.query ? `<br>query: <span class="mono">${esc(ret.query)}</span>` : "") + `</p>`;
    } else if (ret.budget_tokens !== undefined) {
      retHtml = `<p class="fineprint">No Meko: prompt stuffed with the handbook + ${ret.included_tickets} past tickets (${num(ret.used_tokens)} / ${num(ret.budget_tokens)} token window, ${ret.dropped_tickets} tickets dropped).</p>`;
    }
    return `<div class="trace-head" style="padding:0;border:0"><div>
        <button class="tab" id="replay-btn" data-trace="replay">▶ Replay steps</button></div></div>
      ${totals}${retHtml}
      <div class="steps">${run.steps.map(stepHtml).join("")}</div>
      <div class="msg" style="margin-top:12px"><span class="label">Final answer</span>${esc(run.answer || "")}</div>`;
  }

  function renderTrace(id) {
    const t = DATA.tickets.find((x) => x.id === id);
    const panel = $("#trace-panel");
    if (!t) { panel.hidden = true; return; }
    panel.hidden = false;

    const meta = `${esc(t.created_at)} · ${esc(t.channel)} · ${esc(t.customer)} · category <b>${esc(t.category)}</b> · root cause <b>${esc(t.root_cause)}</b> ${esc(t.root_cause_name)} · policy <span class="mono">${esc((t.policy_refs || []).join(", "))}</span>`;
    const left = `
      <div class="msg"><span class="label">Original ticket (Korean · synthetic)</span><b>${esc(t.title)}</b>\n${esc(t.body)}</div>
      ${t.gold_answer ? `<div class="msg" style="margin-top:10px"><span class="label">Approved answer (gold)</span>${esc(t.gold_answer)}</div>` : ""}
      <p class="fineprint">check terms: ${(t.check_terms || []).map((c) => `<span class="mono">${esc(c)}</span>`).join(" · ")}<br>
      required actions: <span class="mono">${esc((t.required_actions || []).join(" → "))}</span></p>`;

    let right = "";
    if (t.status === "repeat") {
      const tabs = `<div class="tabs">
          <button class="tab ${currentTab === "memory" ? "active" : ""}" data-tab="memory">With Memory (Meko)</button>
          <button class="tab ${currentTab === "baseline" ? "active" : ""}" data-tab="baseline">Baseline (no Meko, 8k)</button>
          <button class="tab ${currentTab === "baseline4k" ? "active" : ""}" data-tab="baseline4k">Baseline (4k)</button>
        </div>`;
      const run = currentTab === "memory" ? t.trace : currentTab === "baseline" ? t.baseline_trace : t.baseline_4k_trace;
      right = tabs + `<div id="trace-slot">${traceHtml(t, run)}</div>`;
    } else if (t.status === "seed") {
      right = `<h4>First-time trace (day 0)</h4><div id="trace-slot">${traceHtml(t, t.trace)}</div>`;
    } else {
      right = `<div class="msg"><span class="label">Not in the benchmark</span>One-off inquiry — this root cause never repeats, so there is no reused card to show. Triage classifies it as <b>${esc(t.category)}</b> / <b>${esc(t.root_cause)}</b>.</div>`;
    }

    panel.innerHTML = `
      <div class="trace-head">
        <div><h3><span class="tid" style="font-size:14px">${t.id}</span> ${esc(t.title)}</h3>
        <div class="meta">${meta}</div></div>
        <div><span class="pill p-${t.status === "one_off" ? "oneoff" : t.status}">${esc(STATUS_LABEL[t.status])}</span>
        <span class="mono" style="margin-left:8px;color:#9db9ff">${esc(t.resolution_code)}</span></div>
      </div>
      <div class="trace-body">
        <div>${left}</div>
        <div>${right}</div>
      </div>`;

    panel.querySelectorAll(".tab[data-tab]").forEach((b) => b.addEventListener("click", () => {
      currentTab = b.dataset.tab; renderTrace(id);
    }));
    const replay = panel.querySelector("#replay-btn");
    if (replay) replay.addEventListener("click", () => replaySteps(panel));
    // reveal steps right away but animate in
    panel.querySelectorAll(".step").forEach((s, i) => setTimeout(() => s.classList.add("show"), 40 * i));
  }

  function replaySteps(panel) {
    const steps = panel.querySelectorAll(".step");
    steps.forEach((s) => s.classList.remove("show"));
    steps.forEach((s, i) => setTimeout(() => s.classList.add("show"), 450 * (i + 1)));
  }

  /* --------------------------------------------------------------- approval */
  function renderApproval() {
    const q = DATA.approval_queue || [];
    $("#approval-grid").innerHTML = q.map((a) =>
      `<div class="approval-card">
        <div class="top"><span class="code">${esc(a.id)} · ${esc(a.ticket_id)}</span>
          <span class="badge-ok">${esc(a.status)}</span></div>
        <div class="ttl">${esc(a.title)}</div>
        <div class="who">${esc(a.resolution_code)} · approved by <b>${esc(a.approved_by || "—")}</b><br>
          memory <span class="mono">${esc((a.memory_id || "").slice(0, 8))}…</span>${a.promoted_at ? " · promoted " + esc(a.promoted_at.slice(0, 16)) : ""}</div>
      </div>`).join("");
  }

  /* ------------------------------------------------------------------ meko */
  function renderMeko() {
    const m = DATA.meko, c = m.counts || {};
    const rows = [
      ["Collective memories (promoted)", c.collective_memory_count],
      ["Knowledge-base documents", c.knowledge_base_file_count],
      ["Knowledge chunks", c.knowledge_chunk_count],
      ["Private memories / learnings", (c.memory_count != null ? c.memory_count : "–") + " / " + (c.learnings_count != null ? c.learnings_count : "–")],
      ["Datapack", m.datapack_name]
    ];
    $("#meko-counts").innerHTML = `<h3>Datapack counts</h3>` + rows.map(([k, v]) =>
      `<div class="count-row"><span>${esc(k)}</span><b>${esc(v == null ? "–" : v)}</b></div>`).join("") +
      `<p class="fineprint">Day-0 snapshot datapack: <span class="mono">${esc((DATA.meta.day0_datapack_id || "").slice(0, 8))}…</span> (handbook only, used for the first-time arm).</p>`;

    $("#meko-memories").innerHTML = `<h3>Promoted resolution cards (Collective Memory)</h3><div class="mem-list">` +
      m.memory_items.map((x) =>
        `<div class="mem"><span><span class="k">${esc(x.ticket_id)}</span> · ${esc(x.resolution_code)}</span>
         <span style="color:var(--dim)" class="mono">${esc((x.memory_id || "").slice(0, 8))}…</span></div>`).join("") +
      `</div><p class="fineprint">${m.kb_docs.length} KB docs: ${esc(m.kb_docs.slice(0, 3).join(", "))}${m.kb_docs.length > 3 ? " …" : ""}<br>Artifacts: ${esc((m.artifacts || []).join(", "))}</p>`;

    $("#meko-tools").innerHTML = `<h3>Meko tools exercised by the pipeline</h3><div class="tool-list">` +
      m.tools_used.map((t) => `<span class="tool">${esc(t)}</span>`).join("") + `</div>` +
      `<p class="fineprint">Promoted memories are keyword-indexed only on Meko Cloud (yugabyte/meko #548), so each human-approved card is also filed as a Korean knowledge-base document — that is the chunk <code>context_search</code> retrieves (distance ≈ 0.22–0.49).</p>`;
  }

  boot().catch((err) => {
    console.error(err);
    document.getElementById("kpis").innerHTML =
      `<div class="kpi"><div class="value">!</div><div class="label">Could not load data/data.json — open the site over HTTP.</div></div>`;
  });
})();

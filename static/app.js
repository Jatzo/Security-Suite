// Security+ SY0-701 study interface. Plain ES module, no dependencies.
// Rule: every learner-entered or data string goes through esc(); only *_html fields from the
// server (already escaped by the server's Markdown renderer) are inserted as HTML.

import * as deck from "/static/acronym-deck.js";

const view = document.getElementById("view");
const LEVELS = ["Not started", "Introduced", "Developing", "Practising", "Proficient", "Exam ready"];
const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const TYPE_LABELS = { single: "Single answer", multi: "Multiple answer", pbq_match: "Performance-based: matching", pbq_order: "Performance-based: ordering",
  pbq_firewall: "Performance-based: firewall rules", pbq_log: "Performance-based: log analysis" };
const FW_COLUMNS = [["source", "Source"], ["destination", "Destination"], ["protocol", "Protocol"], ["port", "Port"], ["action", "Action"]];
let timerHandle = null;
let diagramObserver = null;
let activeState = null; // answer state of the question on screen; locked once feedback is shown

// ------------------------------------------------------------------ utilities
function esc(v) {
  return String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
async function api(path, opts = {}) {
  const init = { method: opts.method || "GET", headers: {} };
  if (init.method !== "GET") {
    init.headers["X-Tutor-Request"] = "1";
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(opts.body || {});
  }
  const res = await fetch(path, init);
  let data = null;
  try { data = await res.json(); } catch { data = null; }
  if (!res.ok) throw new Error((data && data.error) || `Request failed (${res.status})`);
  return data;
}
const post = (path, body) => api(path, { method: "POST", body });
function toast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toast._h);
  toast._h = setTimeout(() => t.classList.remove("show"), 4200);
}
function firstTryCell(t) {
  const f = t.first_try;
  if (!f || !f.n) return `<span class="muted">n/a</span>`;
  const flag = t.level >= 4 && f.n >= 8 && f.accuracy < 0.6 ? ` <span class="chip bad" title="The level looks higher than your first-try accuracy supports">check</span>` : "";
  return `${pct(f.accuracy)} <span class="muted small">of ${f.n}</span>${flag}`;
}
function chip(level) { return `<span class="chip l${level}">${esc(LEVELS[level])}</span>`; }
function pct(x, digits = 0) { return x == null ? "n/a" : `${(x * 100).toFixed(digits)}%`; }
function fmtDate(iso) {
  if (!iso) return "";
  const d = new Date(iso.length === 10 ? iso + "T12:00:00" : iso);
  return d.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
}
function bar(value, max = 100) { return `<div class="bar" role="img" aria-label="${Math.round(value)}%"><span style="width:${Math.max(0, Math.min(100, (value / max) * 100))}%"></span></div>`; }
function setNav(name) {
  document.querySelectorAll("[data-nav]").forEach((a) => a.classList.toggle("active", a.dataset.nav === name));
}
function go(hash) { if (location.hash === hash) route(); else location.hash = hash; }
function stopTimer() { if (timerHandle) { clearInterval(timerHandle); timerHandle = null; } }
function on(sel, ev, fn) { view.querySelectorAll(sel).forEach((el) => el.addEventListener(ev, fn)); }
function errorBox(e) { return `<div class="notice bad">${esc(e.message || e)}</div>`; }

// ------------------------------------------------------------------ activity launcher
async function startActivity(kind, ref) {
  try {
    const map = {
      diagnostic: { kind: "diagnostic" }, review: { kind: "review" }, daily_quiz: { kind: "daily_quiz" },
      cumulative_quiz: { kind: "cumulative_quiz" }, remediation: { kind: "remediation" },
      pbq_practice: { kind: "pbq_practice" }, contrast: { kind: "contrast" },
      domain_quiz: { kind: "domain_quiz", domain: ref }, mock: { kind: "mock", length: ref === "half" ? "half" : "full", unseen_only: ref === "unseen" },
      unseen_mock: { kind: "mock", length: "full", unseen_only: true },
    };
    if (kind === "lesson") return go(`#/lesson/${ref}`);
    if (kind === "resume_session") return go(`#/session/${ref}`);
    if (kind === "setup") return go("#/setup");
    if (kind === "mock_review") return go("#/mocks");
    if (kind === "recall") return go("#/glossary");
    if (kind === "exam_technique") return go("#/mocks");
    if (kind === "slideshows") return go("#/practice");
    if (kind === "challenge") return go("#/challenge");
    if (kind === "catch_up") return go("#/plan");
    if (!map[kind]) return toast("Unknown activity.");
    const r = await post("/api/sessions", map[kind]);
    go(`#/session/${r.session_id}`);
  } catch (e) { toast(e.message); }
}
function activityButton(a, label = "Start") {
  if (a.done) return `<span class="chip good">Done</span>`;
  return `<button data-act="${esc(a.kind)}" data-ref="${esc(a.ref ?? "")}">${esc(label)}</button>`;
}
function wireActivityButtons() {
  on("[data-act]", "click", (e) => startActivity(e.currentTarget.dataset.act, e.currentTarget.dataset.ref || null));
}

// ------------------------------------------------------------------ notices
async function loadNotices() {
  try {
    const n = await api("/api/notices");
    const box = document.getElementById("notices");
    box.innerHTML = n.notices.map((m) => `<div class="notice warn">${esc(m)}</div>`).join("") +
      (n.content_errors ? `<div class="notice warn">${n.content_errors} course content item(s) failed validation and are hidden. See Sources for details.</div>` : "");
  } catch { /* the main view will show any connection problem */ }
}

// ------------------------------------------------------------------ setup
async function viewSetup() {
  setNav("settings");
  const s = await api("/api/settings");
  const today = new Date(s.today + "T12:00:00");
  const exam = new Date(today); exam.setDate(exam.getDate() + 30);
  const iso = (d) => d.toISOString().slice(0, 10);
  view.innerHTML = `
    <h1>Set up your 30-day course</h1>
    <p class="muted">Your plan is built from your exam date and the time you can study each day. You can change these at any time and the plan will rebalance without dropping any objective.</p>
    <form id="setup" class="card" style="max-width:560px">
      <div class="field"><label for="exam">Target exam date</label><input id="exam" type="date" required value="${esc(s.settings.exam_date || iso(exam))}"></div>
      <div class="field"><label for="start">Course start date</label><input id="start" type="date" required value="${esc(s.settings.start_date || s.today)}"></div>
      <div class="field"><label for="mins">Study minutes per day</label><input id="mins" type="number" min="20" max="600" step="5" value="${esc(s.settings.minutes_per_day || 120)}"></div>
      <div class="field"><label for="rest">Lighter review and catch-up day</label>
        <select id="rest"><option value="none">None</option>${WEEKDAYS.map((d, i) => `<option value="${i}" ${(s.settings.rest_weekday ?? 6) === i ? "selected" : ""}>${d}</option>`).join("")}</select></div>
      <p class="small muted">SY0-701 (English) retires on 11 June 2027 according to CompTIA. Check that you book SY0-701, not its successor.</p>
      <button class="primary big" type="submit">Build my plan</button>
      <div id="setup-err"></div>
    </form>`;
  document.getElementById("setup").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await post("/api/settings", {
        exam_date: document.getElementById("exam").value, start_date: document.getElementById("start").value,
        minutes_per_day: Number(document.getElementById("mins").value), rest_weekday: document.getElementById("rest").value,
      });
      toast("Plan created.");
      go("#/dashboard");
    } catch (err) { document.getElementById("setup-err").innerHTML = errorBox(err); }
  });
}

// ------------------------------------------------------------------ dashboard
async function viewDashboard() {
  setNav("dashboard");
  const d = await api("/api/dashboard");
  if (!d.configured) return go("#/setup");
  const c = d.course, n = d.next, r = d.readiness;
  const today = d.today;
  const last = d.last_session;
  const reviewMax = Math.max(1, ...d.reviews.map((x) => x.count));
  view.innerHTML = `
    <div class="spread"><div><h1>Day ${c.day} of ${c.total_days}</h1>
      <p class="muted">${c.days_to_exam} day(s) until your exam on ${esc(fmtDate(c.exam_date))}.</p></div>
      <div class="small muted">Studied today: ${d.study_minutes.today} min. Last 7 days: ${d.study_minutes.last7} min.</div></div>
    ${c.warnings.map((w) => `<div class="notice warn">${esc(w)}</div>`).join("")}
    <div class="card hero stack">
      <div><div class="statlabel">Continue learning</div><div class="label">${esc(n.label)}</div><p class="muted small">${esc(n.reason || "")}</p></div>
      <div><button class="primary big" id="continue">Continue</button></div>
    </div>
    ${last ? `<div class="card"><h2>${last.is_today ? "Earlier today" : "Last session"} (${esc(fmtDate(last.day))})</h2>
      <p>${last.questions_answered} question(s) answered, ${last.mistakes} mistake(s).
      ${last.lessons_completed.length ? `Completed lesson(s): ${last.lessons_completed.map(esc).join(", ")}.` : ""}</p>
      <ul class="small">${last.sessions.map((s) => `<li>${esc(s.title)}${s.percent != null ? `: ${s.percent}%` : ""}</li>`).join("")}</ul></div>` : ""}
    <div class="grid two">
      <div class="card"><h2>Today${today ? `: ${esc(today.title)}` : ""}</h2>
        ${today ? `<ul class="acts">${today.activities.map((a) => `<li><span class="tick ${a.done ? "done" : ""}">${a.done ? "&#10003;" : "&#9675;"}</span><span style="flex:1">${esc(a.label)} <span class="muted small">(${a.minutes} min)</span></span>${activityButton(a)}</li>`).join("")}</ul>
        <h3>Done when</h3><ul class="small">${today.completion_criteria.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : `<p class="muted">No plan day for today. Check your dates in Settings.</p>`}
      </div>
      <div class="card"><h2>Overall progress</h2>
        <div class="grid three">
          <div><div class="stat">${d.progress.lessons_completed}/${d.progress.lessons_total}</div><div class="statlabel">lessons completed</div></div>
          <div><div class="stat">${d.progress.topics_practising}/${d.progress.topics_total}</div><div class="statlabel">sub-objectives at Practising+</div></div>
          <div><div class="stat">${d.progress.objectives_practising}/${d.progress.objectives_total}</div><div class="statlabel">objectives at Practising+</div></div>
        </div>
        <h3>Domains</h3>
        ${d.domains.map((x) => `<div style="margin-bottom:10px"><div class="spread small"><span>${esc(x.id)}. ${esc(x.name)} <span class="muted">(${x.weight}%)</span></span><span class="muted">${x.practising_or_better}/${x.topics} at Practising+</span></div>${bar(x.mastery_pct)}</div>`).join("")}
      </div>
    </div>
    <div class="grid three">
      <div class="card"><h2>Reviews due</h2>
        <div class="mini-bars">${d.reviews.map((x) => `<div style="height:${(x.count / reviewMax) * 100}%"><span>${x.count}</span></div>`).join("")}</div>
        <div class="mini-labels">${d.reviews.map((x, i) => `<span>${i === 0 ? "Today" : esc(fmtDate(x.date).split(" ")[0])}</span>`).join("")}</div>
        <p style="margin-top:12px"><a href="#/revision">Open revision</a></p></div>
      <div class="card"><h2>Weakest areas</h2>
        ${d.weakest.length ? `<ul class="small">${d.weakest.map((w) => `<li>${esc(w.objective_id)} ${esc(w.name)} ${chip(w.level)} <span class="muted">${pct(w.accuracy)} of ${w.attempts}</span></li>`).join("")}</ul>` : `<p class="muted small">Answer some questions to see where you are weakest.</p>`}
        ${d.confusions.length ? `<h3>Concepts you confuse</h3><ul class="small">${d.confusions.map((p) => `<li>${esc(p.chosen_label)} <span class="muted">vs</span> ${esc(p.correct_label)} (${p.count}x)</li>`).join("")}</ul>` : ""}</div>
      <div class="card"><h2>Readiness estimate</h2>
        <p><span class="chip info">${esc(r.label)}</span></p>
        <ul class="small">${r.reasons.slice(0, 4).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
        <p class="small muted">${esc(r.disclaimer)}</p></div>
    </div>
    <div class="grid two">
      <div class="card"><h2>Recent quizzes</h2>
        ${d.recent_sessions.length ? `<table><tbody>${d.recent_sessions.map((s) => `<tr><td>${esc(s.title)}</td><td>${s.percent ?? "n/a"}%</td><td><a href="#/results/${s.id}">Review</a></td></tr>`).join("")}</tbody></table>` : `<p class="muted small">No quizzes completed yet.</p>`}</div>
      <div class="card"><h2>Mock exams</h2>
        ${d.mocks.length ? `<table><tbody>${d.mocks.map((m) => `<tr><td>${esc(fmtDate(m.completed_at))}</td><td>${esc(m.title)}</td><td>${m.result ? m.result.percent + "%" : ""}</td><td class="small muted">${m.first_seen && m.first_seen.n ? `${m.first_seen.percent}% on new` : ""}</td><td><a href="#/results/${m.id}">Review</a></td></tr>`).join("")}</tbody></table>` : `<p class="muted small">No mock exams yet. They are scheduled in the final phase of your plan.</p>`}
        <p class="small muted">Mock percentages are practice scores, not CompTIA scaled scores.</p></div>
    </div>`;
  document.getElementById("continue").addEventListener("click", () => startActivity(n.kind, n.lesson_id || n.session_id || n.ref));
  wireActivityButtons();
}

// ------------------------------------------------------------------ plan
// "#/plan/top" opens the plan at day 1 instead of scrolling to today, so a link can show the whole course.
async function viewPlan(mode) {
  setNav("plan");
  const p = await api("/api/plan");
  if (!p) return go("#/setup");
  view.innerHTML = `
    <div class="spread"><div><h1>Your study plan</h1><p class="muted">${p.total_days} days, exam on ${esc(fmtDate(p.exam_date))}. ${p.minutes_per_day} minutes per day. Last rebuilt: ${esc(p.reason)}.</p></div>
    <div class="row"><button id="rebalance">Rebalance from today</button><a class="btn" href="#/settings">Change dates or time</a></div></div>
    ${p.warnings.map((w) => `<div class="notice warn">${esc(w)}</div>`).join("")}
    <p class="small muted">Days ${p.final_phase_start_day} to ${p.total_days} are the final phase: timed mocks, remediation and exam technique. If you fall behind, unfinished lessons are carried forward automatically; nothing is skipped.</p>
    <ul class="daylist">${p.days.map((d) => `
      <li class="${d.is_today ? "today" : ""} ${d.past ? "past" : ""}" id="day-${d.day}">
        <div class="spread"><strong>Day ${d.day}: ${esc(d.title)}</strong>
          <span class="row"><span class="small muted">${esc(fmtDate(d.date))} &middot; about ${d.est_minutes} min</span>
          <span class="chip ${d.status === "complete" ? "good" : d.status === "missed" ? "bad" : d.status === "partial" ? "warn" : ""}">${esc(d.status.replace("_", " "))}</span></span></div>
        ${d.objectives.length ? `<div class="small muted">Objectives: ${d.objectives.map(esc).join(", ")}</div>` : ""}
        <ul class="acts">${d.activities.map((a) => `<li><span class="tick ${a.done ? "done" : ""}">${a.done ? "&#10003;" : "&#9675;"}</span><span style="flex:1">${esc(a.label)} <span class="muted small">(${a.minutes} min)</span></span>
          ${!a.done && ["recall", "exam_technique", "slideshows", "challenge"].includes(a.kind) && d.is_today ? `<button data-manual="${esc(a.kind)}">Mark done</button>` : ""}
          ${!a.done && (d.is_today || d.status === "missed" || d.status === "partial") ? activityButton(a, "Start") : ""}</li>`).join("")}</ul>
        <details><summary class="small">Completion criteria</summary><ul class="small">${d.completion_criteria.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
        ${d.warnings.map((w) => `<p class="small" style="color:var(--warn)">${esc(w)}</p>`).join("")}</details>
      </li>`).join("")}</ul>`;
  document.getElementById("rebalance").addEventListener("click", async () => {
    try { await post("/api/plan/rebalance"); toast("Plan rebalanced from today."); viewPlan(); } catch (e) { toast(e.message); }
  });
  on("[data-manual]", "click", async (e) => {
    try { await post("/api/plan/manual", { activity: e.currentTarget.dataset.manual }); viewPlan(); } catch (err) { toast(err.message); }
  });
  wireActivityButtons();
  const t = view.querySelector("li.today");
  if (t && mode !== "top") t.scrollIntoView({ block: "center" });
}

// ------------------------------------------------------------------ curriculum
async function viewCurriculum() {
  setNav("curriculum");
  const c = await api("/api/curriculum");
  const status = { completed: "good", in_progress: "warn", not_started: "" };
  view.innerHTML = `<h1>Curriculum</h1>
    <p class="muted">Every official SY0-701 objective, its sub-objectives and your mastery. Mastery comes only from your answers, never from reading alone.</p>
    <div class="legend small">${LEVELS.map((_, i) => chip(i)).join(" ")}</div>
    ${c.domains.map((d) => `<h2 style="margin-top:24px">${esc(d.id)}. ${esc(d.name)} <span class="muted small">(${d.weight}% of the exam)</span></h2>
      ${d.objectives.map((o) => `<details><summary>${esc(o.id)} ${esc(o.title)} ${chip(o.level)}</summary>
        <div class="row" style="margin:10px 0">${o.lessons.map((l) => `<a class="btn" href="#/lesson/${esc(l.id)}">${esc(l.id)}: ${esc(l.title)} <span class="chip ${status[l.status] || ""}">${esc(l.status.replace("_", " "))}</span></a>`).join("") || `<span class="muted">No lesson available yet.</span>`}
          <button data-practise="${esc(o.id)}">Practise ${esc(o.id)}</button></div>
        <table><thead><tr><th>Sub-objective</th><th>Mastery</th><th>Questions</th><th>Supplied guide</th></tr></thead><tbody>
        ${o.topics.map((t) => `<tr><td>${esc(t.name)}</td><td>${chip(t.level)}</td><td>${t.questions}</td><td>${esc(t.guide_coverage)}${t.guide_pages.length ? ` (p. ${t.guide_pages.join(", ")})` : ""}</td></tr>`).join("")}</tbody></table>
      </details>`).join("")}`).join("")}`;
  on("[data-practise]", "click", async (e) => {
    try { const r = await post("/api/sessions", { kind: "practice", objectives: [e.currentTarget.dataset.practise], n: 10 }); go(`#/session/${r.session_id}`); } catch (err) { toast(err.message); }
  });
}

// ------------------------------------------------------------------ lesson
async function viewLesson(id, stepParam) {
  setNav("curriculum");
  const L = await api(`/api/lessons/${encodeURIComponent(id)}`);
  const steps = [{ key: "objectives", label: "Objectives" }];
  L.sections.forEach((s, i) => steps.push({ key: `s${i}`, label: `${i + 1}. ${s.heading}`, section: i }));
  steps.push({ key: "exam", label: "Exam relevance" }, { key: "check", label: "Knowledge check" },
    { key: "explain", label: "Explain it" }, { key: "test", label: "Short test" }, { key: "summary", label: "Summary" });
  let step = Math.max(0, Math.min(steps.length - 1, Number(stepParam || 0)));
  if (stepParam == null && L.progress.status === "in_progress") {
    const seen = new Set(L.progress.sections_seen);
    const firstUnseen = L.sections.findIndex((_, i) => !seen.has(i));
    if (firstUnseen > 0) step = firstUnseen + 1;
    else if (firstUnseen === -1) step = steps.findIndex((s) => s.key === (L.progress.knowledge_check ? (L.progress.lesson_test ? "summary" : "test") : "exam"));
  }
  const seen = new Set(L.progress.sections_seen);
  const started = Date.now();
  const s = steps[step];
  const doneKey = (k) => (k.startsWith("s") && seen.has(Number(k.slice(1)))) || (k === "check" && L.progress.knowledge_check) || (k === "test" && L.progress.lesson_test) || (k === "summary" && L.progress.status === "completed");
  let body = "";
  if (s.key === "objectives") {
    body = `<h2>A. Learning objectives</h2><ul class="prose">${L.learning_objectives.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
      <h3>Official sub-objectives covered</h3>
      ${L.topics.map((t) => `<div class="card" style="margin-bottom:8px"><div class="spread"><strong>${esc(t.name)}</strong>${chip(t.level)}</div><p class="small muted" style="margin:6px 0 0">${t.official_items.map(esc).join("; ")}</p></div>`).join("")}
      <h3>Sources for this lesson</h3>${sourcesBlock(L)}`;
  } else if (s.section != null) {
    body = `<h2>B. ${esc(L.sections[s.section].heading)}</h2><div class="prose">${L.sections[s.section].html}</div>`;
  } else if (s.key === "exam") {
    body = `<h2>C. Exam relevance</h2><div class="prose">${L.exam_relevance_html}</div>
      <h3>Common misconceptions</h3><ul class="prose">${L.misconceptions.map((m) => `<li><strong>Misconception:</strong> ${esc(m.misconception)}<br><strong>Correction:</strong> ${esc(m.correction)}</li>`).join("")}</ul>
      <p class="small muted">No claim is made that any particular question or wording will appear on the real exam.</p>`;
  } else if (s.key === "check" || s.key === "test") {
    const info = s.key === "check" ? L.progress.knowledge_check : L.progress.lesson_test;
    const kind = s.key === "check" ? "knowledge_check" : "lesson_test";
    body = `<h2>${s.key === "check" ? "D. Knowledge check" : "F. Short test"}</h2>
      <p>${s.key === "check" ? "Five questions on what you have just read. Each answer is explained, and a wrong answer brings a fresh follow-up question on the same principle." : "A short test with harder, scenario-based questions, ideally after a short break."}</p>
      ${info ? `<p><span class="chip good">Completed: ${info.result ? info.result.percent : "?"}%</span> <a href="#/results/${info.id}">Review answers</a></p>
        <button data-start="${kind}">Practise again</button>` : `<button class="primary" data-start="${kind}">Start ${s.key === "check" ? "knowledge check" : "short test"}</button>`}`;
  } else if (s.key === "explain") {
    body = `<h2>Explain it in your own words</h2><p class="muted">Write your answer before you look at the model answer. Your explanations are saved to your notes.</p>
      ${L.explain_prompts.map((p) => `<div class="card" style="margin-bottom:12px"><p><strong>${esc(p.prompt)}</strong></p>
        <textarea id="exp-${p.index}" aria-label="Your explanation"></textarea>
        <div class="row" style="margin-top:8px"><button data-explain="${p.index}">Save and compare</button></div><div id="model-${p.index}"></div></div>`).join("")}`;
  } else if (s.key === "summary") {
    const weak = L.topics.filter((t) => t.level < 3);
    body = `<h2>Lesson summary</h2>
      <p><span class="chip ${L.progress.status === "completed" ? "good" : "warn"}">Lesson ${esc(L.progress.status.replace("_", " "))}</span> <span class="small muted">${esc(L.completion_rule)}</span></p>
      <div class="prose">${L.summary_html}</div>
      <h3>Essential terms and acronyms</h3><div class="table-wrap"><table><tbody>${L.key_terms.map((k) => `<tr><th style="width:30%">${esc(k.term)}</th><td>${esc(k.definition)}</td></tr>`).join("")}</tbody></table></div>
      <h3>Key distinctions</h3>${L.key_distinctions.map((k) => `<div class="card" style="margin-bottom:8px"><strong>${k.concepts.map(esc).join(" vs ")}</strong><div class="prose">${k.html}</div></div>`).join("")}
      <h3>Your mistakes in this lesson</h3>
      ${L.mistakes.length ? `<ul class="small">${L.mistakes.map((m) => `<li>${m.dont_know ? "<em>You asked to see the answer.</em> " : ""}${m.misconception ? `<strong>Misconception:</strong> ${esc(m.misconception)} ` : ""}<span class="muted">Principle: ${esc(m.teaching_point)}</span></li>`).join("")}</ul>` : `<p class="muted small">No mistakes recorded in this lesson's questions.</p>`}
      <h3>Objective status</h3>
      <table><thead><tr><th>Sub-objective</th><th>Mastery</th><th>Next review</th></tr></thead><tbody>${L.topics.map((t) => `<tr><td>${esc(t.name)}</td><td>${chip(t.level)}</td><td>${t.next_review ? esc(fmtDate(t.next_review)) : "after your first answers"}</td></tr>`).join("")}</tbody></table>
      <h3>Review recommendation</h3>
      <p>${weak.length ? `Still requiring work: ${weak.map((t) => esc(t.name)).join("; ")}. These will come back in spaced review, starting the day after you first answer them. Practising this objective again today would help.` : "Every sub-objective here is at Practising or better. Keep up the scheduled reviews to retain it."}</p>
      <div class="row"><button data-practise-obj="${esc(L.objective_id)}">Practise objective ${esc(L.objective_id)}</button><a class="btn" href="#/curriculum">Back to curriculum</a></div>
      <h3>Your notes on this lesson</h3>
      ${L.notes.map((nt) => `<div class="card small" style="margin-bottom:6px">${nt.prompt ? `<strong>${esc(nt.prompt)}</strong><br>` : ""}${esc(nt.body)}</div>`).join("")}
      <textarea id="note" aria-label="New note" placeholder="Add a note in your own words"></textarea><div class="row" style="margin-top:6px"><button id="save-note">Save note</button></div>`;
  }
  view.innerHTML = `
    <p class="small muted"><a href="#/curriculum">Curriculum</a> / Domain ${esc(L.domain_id)} / ${esc(L.objective_id)}</p>
    <h1>${esc(L.id)}: ${esc(L.title)}</h1>
    <p class="muted small">Objective ${esc(L.objective_id)}: ${esc(L.objective_title)} &middot; about ${L.estimated_minutes} minutes</p>
    <ol class="steps">${steps.map((x, i) => `<li><button data-step="${i}" class="${i === step ? "current" : doneKey(x.key) ? "done" : ""}">${esc(x.label)}</button></li>`).join("")}</ol>
    <div class="card">${body}</div>
    <div class="spread" style="margin-top:14px">
      <button id="prev" ${step === 0 ? "disabled" : ""}>Previous</button>
      <button class="primary" id="next" ${step === steps.length - 1 ? "disabled" : ""}>Next</button></div>`;
  const leave = async () => {
    if (s.section != null) {
      try { await post(`/api/lessons/${encodeURIComponent(id)}/section`, { index: s.section, seconds: Math.round((Date.now() - started) / 1000) }); } catch (e) { toast(e.message); }
    }
  };
  const toStep = async (i) => { await leave(); go(`#/lesson/${id}/${i}`); };
  on("[data-step]", "click", (e) => toStep(Number(e.currentTarget.dataset.step)));
  document.getElementById("prev").addEventListener("click", () => toStep(step - 1));
  document.getElementById("next").addEventListener("click", () => toStep(step + 1));
  on("[data-start]", "click", async (e) => {
    try {
      const r = await post(`/api/lessons/${encodeURIComponent(id)}/session`, { kind: e.currentTarget.dataset.start });
      sessionStorage.setItem(`return-${r.session_id}`, `#/lesson/${id}/${step}`);
      go(`#/session/${r.session_id}`);
    } catch (err) { toast(err.message); }
  });
  on("[data-explain]", "click", async (e) => {
    const i = e.currentTarget.dataset.explain;
    try {
      const r = await post(`/api/lessons/${encodeURIComponent(id)}/explain`, { index: Number(i), answer: document.getElementById(`exp-${i}`).value });
      document.getElementById(`model-${i}`).innerHTML = `<div class="feedback"><strong>Model answer</strong><div class="prose">${r.model_answer_html}</div><p class="small muted">Compare honestly: what did you miss or state imprecisely? Your answer is saved in your notes.</p></div>`;
    } catch (err) { toast(err.message); }
  });
  on("[data-practise-obj]", "click", async (e) => {
    try { const r = await post("/api/sessions", { kind: "practice", objectives: [e.currentTarget.dataset.practiseObj], n: 10 }); go(`#/session/${r.session_id}`); } catch (err) { toast(err.message); }
  });
  const saveNote = document.getElementById("save-note");
  if (saveNote) saveNote.addEventListener("click", async () => {
    try { await post("/api/notes", { body: document.getElementById("note").value, lesson_id: id }); toast("Note saved."); viewLesson(id, step); } catch (err) { toast(err.message); }
  });
  window.scrollTo(0, 0);
}
function sourcesBlock(L) {
  const g = L.guide_refs.filter((x) => x.pages.length).map((x) => `<li><span class="chip">Supplied guide (unofficial)</span> ${esc(x.section || "")} p. ${x.pages.join(", ")} (${esc(x.coverage)} coverage)${x.note ? `: ${esc(x.note)}` : ""}</li>`).join("");
  const notes = L.guide_accuracy_notes.map((n) => `<li><span class="chip warn">Guide correction</span> p. ${n.pages.join(", ")}: ${esc(n.correction)}</li>`).join("");
  const supp = L.supplementary_sources.map((x) => `<li><span class="chip info">Supplementary</span> <a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">${esc(x.title)}</a>${x.used_for ? ` <span class="muted">(${esc(x.used_for)})</span>` : ""}</li>`).join("");
  return `<ul class="small"><li><span class="chip good">Official</span> CompTIA SY0-701 Exam Objectives v5.0, objective ${esc(L.objective_id)}</li>${g}${notes}${supp}
    <li><span class="chip">Lesson text</span> Original explanation written for this course from the sources above.</li></ul>`;
}

// ------------------------------------------------------------------ sessions
async function viewSession(id) {
  setNav("practice");
  stopTimer();
  const S = await api(`/api/sessions/${id}`);
  if (S.status !== "active") return go(`#/results/${id}`);
  renderQuestion(S);
}
function renderQuestion(S) {
  const cur = S.current, q = cur.question;
  const deferred = S.feedback === "deferred";
  const state = { choice: null, choices: new Set(), confidence: null, match: {}, order: q.steps ? q.steps.map((s) => s.token) : [], start: Date.now(),
    rules: Array.from({ length: q.rule_count || 0 }, () => ({})), lines: new Set(), fields: {}, picked: null, locked: false, redraw: null };
  activeState = state;
  const saved = cur.saved_response && cur.saved_response.value;
  if (saved) {
    if (saved.choice) state.choice = saved.choice;
    if (saved.choices) state.choices = new Set(saved.choices);
    if (saved.answers) state.match = { ...saved.answers };
    if (saved.order) state.order = saved.order.slice();
    if (saved.rules) state.rules = saved.rules.map((r) => ({ ...r }));
    if (saved.lines) state.lines = new Set(saved.lines);
    if (saved.fields) state.fields = { ...saved.fields };
    state.confidence = cur.saved_response.confidence ?? null;
  }
  const letters = "ABCDEF";
  let answerHtml = "";
  if (q.type === "single" || q.type === "multi") {
    const multi = q.type === "multi";
    answerHtml = `${multi ? `<p class="small"><strong>Select ${q.select}.</strong></p>` : ""}<ul class="options">${q.options.map((o, i) => `
      <li><label class="option" data-key="${esc(o.key)}"><input type="${multi ? "checkbox" : "radio"}" name="opt" value="${esc(o.key)}">
      <span class="letter">${letters[i]}.</span><span class="text">${o.html}</span></label></li>`).join("")}</ul>`;
  } else if (q.type === "pbq_match") {
    answerHtml = `${q.exhibit_html ? `<div>${q.exhibit_html}</div>` : ""}${q.diagram ? diagramHtml(q) : ""}<div>${q.diagram ? `<h4>Placement list</h4>` : ""}${q.pairs.map((p) => `<div class="match-row"><div>${p.html}</div>
      <select data-pair="${esc(p.token)}" aria-label="Category"><option value="">Choose...</option>${q.categories.map((c) => `<option>${esc(c)}</option>`).join("")}</select></div>`).join("")}</div>`;
  } else if (q.type === "pbq_order") {
    answerHtml = `${q.exhibit_html ? `<div>${q.exhibit_html}</div>` : ""}<p class="small muted">Use the arrows to put the steps in order, first at the top.</p><ol class="order-list" id="order"></ol>`;
  } else if (q.type === "pbq_firewall") {
    answerHtml = `${q.exhibit_html ? `<div>${q.exhibit_html}</div>` : ""}${firewallHtml(q)}`;
  } else if (q.type === "pbq_log") {
    answerHtml = `${q.exhibit_html ? `<div>${q.exhibit_html}</div>` : ""}${logHtml(q)}`;
  }
  const timer = S.deadline_at ? `<span class="timer" id="timer" aria-live="off"></span>` : "";
  view.innerHTML = `
    <div class="spread"><div><h1>${esc(S.title)}</h1><p class="muted small">${esc(S.label)}. Question ${cur.index + 1} of ${S.total}${deferred ? `, ${S.answered} answered` : ""}.
      ${deferred ? "Answers and explanations are shown after you submit." : "Each answer is explained straight away."}</p></div>
      <div class="row">${timer}<button id="abandon" class="link">${deferred ? "Abandon" : "End session"}</button></div></div>
    ${deferred ? `<div class="navigator" aria-label="Question navigator">${S.navigator.map((n) => `<button data-goto="${n.index}" class="${n.index === cur.index ? "current" : ""} ${n.answered ? "answered" : ""} ${n.flagged ? "flagged" : ""}" aria-label="Question ${n.index + 1}${n.answered ? ", answered" : ""}${n.flagged ? ", flagged" : ""}">${n.index + 1}</button>`).join("")}</div>` : ""}
    ${S.contrast ? `<div class="card" style="margin-bottom:14px"><h2>Contrast drill: ${S.contrast.concepts.map(esc).join(" vs ")}</h2><p class="small muted">You have mixed these up before. Look for the clue in each scenario that separates them.</p>${S.contrast.distinctions.map((d) => `<div><strong>${d.concepts.map(esc).join(" vs ")}</strong><div class="prose">${d.html}</div></div>`).join("")}</div>` : ""}
    <div class="card question">
      <div class="meta">${esc(typeLabel(q))}${cur.is_follow_up ? ` &middot; <span class="chip info">Follow-up: same principle, new context</span>` : ""}</div>
      <div class="prose">${q.stem_html}</div>
      ${answerHtml}
      <div class="confidence" role="group" aria-label="Confidence"><span class="small muted">How sure are you?</span>
        ${[[1, "Guessing"], [2, "Unsure"], [3, "Sure"]].map(([v, l]) => `<button type="button" data-conf="${v}" aria-pressed="false">${l}</button>`).join("")}</div>
      <div class="row">
        <button class="primary" id="submit">${deferred ? (cur.index + 1 === S.total ? "Save answer" : "Save and next") : "Submit answer"}</button>
        ${deferred ? `<button id="flag">${cur.flagged ? "Unflag" : "Flag for review"}</button><button id="prevq" ${cur.index === 0 ? "disabled" : ""}>Previous</button><button id="skip" ${cur.index + 1 === S.total ? "disabled" : ""}>Skip</button><button id="finish">Submit ${S.kind === "mock" ? "exam" : "assessment"}</button>`
        : `<button id="reveal" class="link">I don't know, show me the answer</button>`}
        ${S.kind === "diagnostic" ? `<button id="dontknow" class="link">I don't know</button>` : ""}
      </div>
      <div id="fb"></div>
    </div>`;
  // selection wiring
  view.querySelectorAll(".option input").forEach((inp) => {
    const key = inp.value;
    if ((q.type === "single" && state.choice === key) || (q.type === "multi" && state.choices.has(key))) { inp.checked = true; inp.closest(".option").classList.add("selected"); }
    inp.addEventListener("change", () => {
      if (q.type === "single") { state.choice = key; view.querySelectorAll(".option").forEach((l) => l.classList.toggle("selected", l.dataset.key === key)); }
      else { inp.checked ? state.choices.add(key) : state.choices.delete(key); inp.closest(".option").classList.toggle("selected", inp.checked); }
    });
  });
  view.querySelectorAll("[data-pair]").forEach((sel) => {
    if (state.match[sel.dataset.pair]) sel.value = state.match[sel.dataset.pair];
    sel.addEventListener("change", () => { state.match[sel.dataset.pair] = sel.value; if (state.redraw) state.redraw(); });
  });
  if (q.diagram) wireDiagram(q, state);
  view.querySelectorAll("[data-rule]").forEach((sel) => {
    const row = state.rules[Number(sel.dataset.rule)];
    if (row && row[sel.dataset.field]) sel.value = row[sel.dataset.field];
    sel.addEventListener("change", () => { state.rules[Number(sel.dataset.rule)][sel.dataset.field] = sel.value; });
  });
  view.querySelectorAll("[data-line]").forEach((b) => {
    const i = Number(b.dataset.line);
    b.setAttribute("aria-pressed", String(state.lines.has(i)));
    b.addEventListener("click", () => {
      if (state.locked) return;
      state.lines.has(i) ? state.lines.delete(i) : state.lines.add(i);
      b.setAttribute("aria-pressed", String(state.lines.has(i)));
    });
  });
  view.querySelectorAll("[data-field-tok]").forEach((sel) => {
    if (state.fields[sel.dataset.fieldTok]) sel.value = state.fields[sel.dataset.fieldTok];
    sel.addEventListener("change", () => { state.fields[sel.dataset.fieldTok] = sel.value; });
  });
  if (q.type === "pbq_order") {
    const byTok = Object.fromEntries(q.steps.map((s) => [s.token, s.html]));
    const draw = () => {
      document.getElementById("order").innerHTML = state.order.map((tok, i) => `<li><span class="pos">${i + 1}.</span><span class="text">${byTok[tok]}</span>
        <button type="button" data-up="${i}" ${i === 0 ? "disabled" : ""} aria-label="Move up">&#8593;</button><button type="button" data-down="${i}" ${i === state.order.length - 1 ? "disabled" : ""} aria-label="Move down">&#8595;</button></li>`).join("");
      view.querySelectorAll("[data-up]").forEach((b) => b.addEventListener("click", () => { const i = +b.dataset.up; [state.order[i - 1], state.order[i]] = [state.order[i], state.order[i - 1]]; draw(); }));
      view.querySelectorAll("[data-down]").forEach((b) => b.addEventListener("click", () => { const i = +b.dataset.down; [state.order[i + 1], state.order[i]] = [state.order[i], state.order[i + 1]]; draw(); }));
    };
    draw();
  }
  const confBtns = view.querySelectorAll("[data-conf]");
  const setConf = (v) => { state.confidence = v; confBtns.forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.conf) === v))); };
  if (state.confidence) setConf(state.confidence);
  confBtns.forEach((b) => b.addEventListener("click", () => setConf(Number(b.dataset.conf))));

  const response = () => {
    if (q.type === "single") return state.choice ? { choice: state.choice } : null;
    if (q.type === "multi") return state.choices.size ? { choices: [...state.choices] } : null;
    if (q.type === "pbq_match") return Object.keys(state.match).length === q.pairs.length && Object.values(state.match).every(Boolean) ? { answers: state.match } : null;
    if (q.type === "pbq_order") return { order: state.order };
    if (q.type === "pbq_firewall") return state.rules.some((r) => Object.values(r).some(Boolean)) ? { rules: state.rules.map((r) => Object.fromEntries(FW_COLUMNS.map(([f]) => [f, r[f] || ""]))) } : null;
    if (q.type === "pbq_log") return q.fields.every((f) => state.fields[f.token]) ? { lines: [...state.lines].sort((a, b) => a - b), fields: state.fields } : null;
    return null;
  };
  const submit = async (dontKnow = false) => {
    const resp = dontKnow ? null : response();
    if (!dontKnow && !resp) return toast(q.type === "pbq_match" ? "Match every item first." : q.type === "pbq_log" ? "Answer every question below the log first." : q.type === "pbq_firewall" ? "Enter at least one rule first." : "Choose an answer first.");
    if (q.type === "multi" && !dontKnow && resp.choices.length !== q.select) return toast(`Select exactly ${q.select}.`);
    try {
      const r = await post(`/api/sessions/${S.id}/answer`, { question_id: q.id, response: resp, confidence: state.confidence, time_taken_sec: Math.round((Date.now() - state.start) / 1000), dont_know: dontKnow });
      if (deferred) {
        const next = await api(`/api/sessions/${S.id}`);
        if (next.status !== "active") return go(`#/results/${S.id}`);
        renderQuestion(next);
      } else {
        showFeedback(S, q, r);
      }
    } catch (e) { toast(e.message); }
  };
  document.getElementById("submit").addEventListener("click", () => submit(false));
  const dk = document.getElementById("dontknow"); if (dk) dk.addEventListener("click", () => submit(true));
  const rv = document.getElementById("reveal");
  if (rv) rv.addEventListener("click", async () => {
    if (!confirm("Show the answer? This question will be recorded as not known, and a fresh follow-up question will be added.")) return;
    try { showFeedback(S, q, await post(`/api/sessions/${S.id}/reveal`, { question_id: q.id })); } catch (e) { toast(e.message); }
  });
  document.getElementById("abandon").addEventListener("click", async () => {
    const msg = deferred ? "Abandon this assessment? Nothing from it will be recorded." : "End this session now? Answers you have given are kept.";
    if (!confirm(msg)) return;
    try { await post(`/api/sessions/${S.id}/abandon`); stopTimer(); go(deferred ? "#/dashboard" : `#/results/${S.id}`); } catch (e) { toast(e.message); }
  });
  if (deferred) {
    on("[data-goto]", "click", async (e) => { try { renderQuestion(await post(`/api/sessions/${S.id}/goto`, { index: Number(e.currentTarget.dataset.goto) })); } catch (err) { toast(err.message); } });
    document.getElementById("flag").addEventListener("click", async () => { try { await post(`/api/sessions/${S.id}/flag`, { index: cur.index }); renderQuestion(await api(`/api/sessions/${S.id}`)); } catch (e) { toast(e.message); } });
    document.getElementById("prevq").addEventListener("click", async () => { try { renderQuestion(await post(`/api/sessions/${S.id}/goto`, { index: cur.index - 1 })); } catch (e) { toast(e.message); } });
    document.getElementById("skip").addEventListener("click", async () => { try { renderQuestion(await post(`/api/sessions/${S.id}/goto`, { index: cur.index + 1 })); } catch (e) { toast(e.message); } });
    document.getElementById("finish").addEventListener("click", async () => {
      const unanswered = S.total - S.answered;
      const flagged = S.navigator.filter((n) => n.flagged).length;
      if (!confirm(`Submit now?${unanswered ? ` ${unanswered} question(s) are unanswered and will be marked wrong.` : ""}${flagged ? ` ${flagged} question(s) are flagged.` : ""}`)) return;
      try { stopTimer(); await post(`/api/sessions/${S.id}/finish`); go(`#/results/${S.id}`); } catch (e) { toast(e.message); }
    });
  }
  if (S.deadline_at) startTimer(S);
  if (cur.answered && cur.feedback) showFeedback(S, q, cur.feedback);
}
function typeLabel(q) { return q.diagram ? "Performance-based: network diagram" : TYPE_LABELS[q.type] || q.type; }
function diagramHtml(q) {
  const zones = q.diagram.zones;
  const cols = Math.max(...zones.map((z) => z.col));
  const names = new Set(zones.map((z) => z.name));
  const bins = q.categories.filter((c) => !names.has(c));
  const box = (name, drop, style = "") => drop
    ? `<div class="zone drop" data-zone="${esc(name)}" data-node="${esc(name)}" role="button" tabindex="0" aria-label="${esc(name)}: place the selected control here" style="${style}"><div class="zone-name">${esc(name)}</div><div class="placed"></div></div>`
    : `<div class="zone fixed" data-node="${esc(name)}" style="${style}"><div class="zone-name">${esc(name)}</div></div>`;
  return `<p class="small muted">Drag each control onto the diagram, or select a control and then select where it goes. The placement list below the diagram does the same job.</p>
    <div class="palette" aria-label="Controls not yet placed"></div>
    <div class="diagram-wrap"><div class="diagram" style="grid-template-columns:repeat(${cols},minmax(0,1fr))"><svg class="links" aria-hidden="true"></svg>
      ${zones.map((z) => box(z.name, z.drop, `grid-row:${z.row};grid-column:${z.col}`)).join("")}</div></div>
    ${bins.length ? `<div class="bins">${bins.map((b) => box(b, true)).join("")}</div>` : ""}
    <p class="sr-only" aria-live="polite" id="placed-msg"></p>`;
}
function wireDiagram(q, state) {
  const byTok = Object.fromEntries(q.pairs.map((p) => [p.token, p.html]));
  const chip = (tok) => `<button type="button" class="chip-ctl${state.picked === tok ? " picked" : ""}" draggable="true" data-ctl="${esc(tok)}" aria-pressed="${state.picked === tok}" ${state.locked ? "disabled" : ""}>${byTok[tok]}</button>`;
  const place = (tok, zone) => {
    if (state.locked) return;
    state.match[tok] = zone;
    state.picked = null;
    view.querySelectorAll("[data-pair]").forEach((sel) => { if (sel.dataset.pair === tok) sel.value = zone; });
    document.getElementById("placed-msg").textContent = `Placed in ${zone}.`;
    draw();
  };
  const draw = () => {
    view.querySelector(".palette").innerHTML = q.pairs.filter((p) => !state.match[p.token]).map((p) => chip(p.token)).join("") || `<span class="small muted">Every control is placed.</span>`;
    view.querySelectorAll(".zone.drop").forEach((z) => {
      z.querySelector(".placed").innerHTML = q.pairs.filter((p) => state.match[p.token] === z.dataset.zone).map((p) => chip(p.token)).join("");
    });
    view.querySelectorAll("[data-ctl]").forEach((b) => {
      b.addEventListener("click", (e) => { e.stopPropagation(); if (state.locked) return; state.picked = state.picked === b.dataset.ctl ? null : b.dataset.ctl; draw(); });
      b.addEventListener("dragstart", (e) => { if (state.locked) return e.preventDefault(); e.dataTransfer.setData("text/plain", b.dataset.ctl); });
      b.addEventListener("dragend", () => view.querySelectorAll(".zone.over").forEach((z) => z.classList.remove("over")));
    });
  };
  view.querySelectorAll(".zone.drop").forEach((z) => {
    z.addEventListener("click", () => { if (state.picked) place(state.picked, z.dataset.zone); });
    z.addEventListener("keydown", (e) => { if ((e.key === "Enter" || e.key === " ") && e.target === z && state.picked) { e.preventDefault(); place(state.picked, z.dataset.zone); } });
    z.addEventListener("dragover", (e) => { if (!state.locked) { e.preventDefault(); z.classList.add("over"); } });
    z.addEventListener("dragleave", () => z.classList.remove("over"));
    z.addEventListener("drop", (e) => { e.preventDefault(); z.classList.remove("over"); const tok = e.dataTransfer.getData("text/plain"); if (byTok[tok]) place(tok, z.dataset.zone); });
  });
  state.redraw = draw;
  draw();
  drawLinks(q);
}
function drawLinks(q) {
  if (diagramObserver) diagramObserver.disconnect();
  const box = view.querySelector(".diagram");
  if (!box || !q.diagram.links.length) return;
  const svg = box.querySelector("svg.links");
  const node = (name) => [...box.querySelectorAll("[data-node]")].find((el) => el.dataset.node === name);
  const paint = () => {
    const b = box.getBoundingClientRect();
    const mid = (el) => { const r = el.getBoundingClientRect(); return [r.left - b.left + r.width / 2, r.top - b.top + r.height / 2]; };
    svg.setAttribute("viewBox", `0 0 ${b.width} ${b.height}`);
    svg.innerHTML = q.diagram.links.map(([a, c]) => {
      const [x1, y1] = mid(node(a)), [x2, y2] = mid(node(c));
      return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"></line>`;
    }).join("");
  };
  diagramObserver = new ResizeObserver(paint);
  diagramObserver.observe(box);
}
function firewallHtml(q) {
  return `<div class="table-wrap"><table><thead><tr><th>Network or host</th><th>Address</th></tr></thead><tbody>${q.networks.map((n) => `<tr><td>${esc(n.name)}</td><td><code>${esc(n.cidr)}</code></td></tr>`).join("")}</tbody></table></div>
    <p class="small muted">Rules are checked from the top and the first match decides. Traffic that matches no rule is denied. Leave unused rows blank. ICMP and ESP have no port, so a rule for them needs Any in the port column.</p>
    <div class="table-wrap"><table class="fw"><thead><tr><th>#</th>${FW_COLUMNS.map(([, l]) => `<th>${l}</th>`).join("")}</tr></thead><tbody>
    ${Array.from({ length: q.rule_count }, (_, i) => `<tr><td>${i + 1}</td>${FW_COLUMNS.map(([f, l]) => `<td><select data-rule="${i}" data-field="${f}" aria-label="Rule ${i + 1} ${l}"><option value=""></option>${q.choices[f].map((v) => `<option>${esc(v)}</option>`).join("")}</select></td>`).join("")}</tr>`).join("")}
    </tbody></table></div>`;
}
function rulesTable(rules) {
  return `<div class="table-wrap"><table><thead><tr><th>#</th>${FW_COLUMNS.map(([, l]) => `<th>${l}</th>`).join("")}</tr></thead><tbody>${rules.map((r, i) => `<tr><td>${i + 1}</td>${FW_COLUMNS.map(([f]) => `<td>${esc(r[f])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}
function logHtml(q) {
  return `${q.log_source ? `<p class="small"><strong>${esc(q.log_source)}</strong></p>` : ""}<p class="small muted">Select every line that shows the attack. Select a line again to clear it.</p>
    <ol class="log">${q.log_lines.map((l, i) => `<li><button type="button" class="logline" data-line="${i}" aria-pressed="false"><span class="ln">${i + 1}</span><code>${esc(l)}</code></button></li>`).join("")}</ol>
    ${q.fields.map((f) => `<div class="match-row"><div>${esc(f.prompt)}</div><select data-field-tok="${esc(f.token)}" aria-label="${esc(f.prompt)}"><option value="">Choose...</option>${f.options.map((o) => `<option>${esc(o)}</option>`).join("")}</select></div>`).join("")}`;
}
function startTimer(S) {
  stopTimer();
  const skew = Date.parse(S.server_now) - Date.now();
  const deadline = Date.parse(S.deadline_at);
  const tick = async () => {
    const left = Math.max(0, Math.round((deadline - (Date.now() + skew)) / 1000));
    const el = document.getElementById("timer");
    if (!el) return stopTimer();
    el.textContent = `${String(Math.floor(left / 60)).padStart(2, "0")}:${String(left % 60).padStart(2, "0")} left`;
    el.classList.toggle("low", left <= 300);
    if (left === 0) {
      stopTimer();
      toast("Time is up. Your exam has been submitted.");
      try { await post(`/api/sessions/${S.id}/finish`); } catch { /* server also enforces the deadline */ }
      go(`#/results/${S.id}`);
    }
  };
  tick();
  timerHandle = setInterval(tick, 1000);
}
function feedbackHtml(q, r) {
  let detail = "";
  if (r.options) {
    detail = `<ul class="rationales">${r.options.map((o, i) => `<li><div class="option ${o.correct ? "is-correct" : o.chosen ? "is-wrong" : ""}" style="cursor:default"><span class="letter">${"ABCDEF"[i]}.</span><span class="text">${o.html}
      <div class="small">${o.correct ? "<strong>Correct.</strong> " : o.chosen ? "<strong>Your choice.</strong> " : ""}${o.rationale_html}</div>
      ${!o.correct && o.misconception ? `<div class="small muted">Misconception behind this option: ${esc(o.misconception)}</div>` : ""}</span></div></li>`).join("")}</ul>`;
  } else if (r.pairs) {
    detail = `<table><thead><tr><th>Item</th><th>Your answer</th><th>Correct</th></tr></thead><tbody>${r.pairs.map((p) => `<tr><td>${p.html}<div class="small muted">${p.rationale_html}</div></td><td>${p.ok ? "&#10003; " : "&#10007; "}${esc(p.given ?? "-")}</td><td>${esc(p.answer)}${p.also_accepted && p.also_accepted.length ? `<div class="small muted">Also accepted: ${p.also_accepted.map(esc).join(", ")}</div>` : ""}</td></tr>`).join("")}</tbody></table>`;
  } else if (r.steps) {
    detail = `<table><thead><tr><th>Correct position</th><th>Step</th><th>You placed it</th></tr></thead><tbody>${r.steps.map((s) => `<tr><td>${s.position}</td><td>${s.html}<div class="small muted">${s.rationale_html}</div></td><td>${s.you_placed ?? "-"}${s.you_placed === s.position ? " &#10003;" : ""}</td></tr>`).join("")}</tbody></table>`;
  } else if (r.tests) {
    detail = `<div class="table-wrap"><table><thead><tr><th>Traffic</th><th>Should be</th><th>Your rules</th></tr></thead><tbody>${r.tests.map((t) => `<tr><td>${esc(t.description)}
      <div class="small muted"><code>${esc(t.source)}</code> to <code>${esc(t.destination)}</code>, ${esc(t.protocol)}${t.port != null ? ` port ${esc(t.port)}` : ""}</div><div class="small muted">${t.rationale_html}</div></td>
      <td>${esc(t.expect)}</td><td>${t.ok ? "&#10003; " : "&#10007; "}${t.got ? `${esc(t.got)} (${t.rule ? `rule ${t.rule}` : "no rule matched, implicit deny"})` : "-"}</td></tr>`).join("")}</tbody></table></div>
      <h4>One ruleset that passes every test</h4>${rulesTable(r.model_rules)}${r.your_rules ? `<h4>Your rules</h4>${r.your_rules.length ? rulesTable(r.your_rules) : `<p class="muted">No rules entered.</p>`}` : ""}`;
  } else if (r.log_lines) {
    const note = (l) => l.attack ? (l.flagged ? "&#10003; shows the attack, you flagged it" : "&#10007; shows the attack, not flagged")
      : l.optional ? `arguable, not scored${l.flagged ? ", you flagged it" : ""}` : l.flagged ? "&#10007; benign, you flagged it" : "";
    detail = `<ol class="log">${r.log_lines.map((l, i) => `<li class="${l.attack ? "attack" : l.optional ? "optional" : ""}"><span class="ln">${i + 1}</span><code>${esc(l.text)}</code>${note(l) ? `<span class="small">${note(l)}</span>` : ""}</li>`).join("")}</ol>
      <table><thead><tr><th>Question</th><th>Your answer</th><th>Correct</th></tr></thead><tbody>${r.fields.map((f) => `<tr><td>${esc(f.prompt)}<div class="small muted">${f.rationale_html}</div>${f.misconception ? `<div class="small muted">Misconception behind your answer: ${esc(f.misconception)}</div>` : ""}</td><td>${f.ok ? "&#10003; " : "&#10007; "}${esc(f.given ?? "-")}</td><td>${esc(f.answer)}</td></tr>`).join("")}</tbody></table>`;
  }
  const verdict = r.unanswered ? "Not answered" : r.dont_know ? "Answer shown" : r.correct ? "Correct" : (r.score > 0 ? `Partly correct (${Math.round(r.score * 100)}%)` : "Not quite");
  return `<div class="verdict ${r.correct ? "good" : "bad"}">${verdict}</div>
    <p class="small muted">Objective ${esc(r.objective_id)}: ${esc(r.objective_title)} &middot; ${(r.topic_names || []).map(esc).join("; ")} &middot; difficulty ${esc(r.difficulty)}/3</p>
    ${!r.correct && r.misconception ? `<p><strong>The misunderstanding behind your answer:</strong> ${esc(r.misconception)}</p>` : ""}
    <h4>Why the correct answer is right</h4><div class="prose">${r.explanation_html}</div>
    <h4>${r.options ? "Every option explained" : "Item by item"}</h4>${detail}
    <p><strong>Principle:</strong> ${esc(r.teaching_point)}</p>
    ${!r.correct ? `<h4>Another example</h4><div class="prose">${r.reinforcement_html}</div>` : ""}
    <details class="challenge"><summary class="small">Think this answer is wrong? Challenge it</summary>
      <div class="field"><label for="ch-${esc(r.question_id)}" class="small">Why does the answer look wrong? A source helps.</label>
      <textarea id="ch-${esc(r.question_id)}" rows="3" maxlength="2000" style="width:100%"></textarea></div>
      <button data-challenge="${esc(r.question_id)}">Send challenge</button></details>`;
}

// One handler for every challenge button, wherever feedback is shown (live feedback or a review page).
view.addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-challenge]");
  if (!btn) return;
  const sid = (location.hash.match(/^#\/(?:session|results)\/(\d+)/) || [])[1];
  const box = btn.closest(".challenge").querySelector("textarea");
  if (!sid) return toast("Open the session again to send a challenge.");
  try {
    await post(`/api/sessions/${sid}/challenge`, { question_id: btn.dataset.challenge, reason: box.value });
    btn.closest(".challenge").innerHTML = `<p class="small"><span class="chip good">Challenge recorded</span> It is saved with your progress, so you can check the answer against the sources.</p>`;
  } catch (err) { toast(err.message); }
});
function showFeedback(S, q, r) {
  if (activeState) activeState.locked = true;
  view.querySelectorAll(".option input, [data-pair], [data-up], [data-down], [data-conf], [data-rule], [data-line], [data-field-tok], [data-ctl]").forEach((el) => (el.disabled = true));
  view.querySelectorAll(".zone.drop").forEach((z) => z.removeAttribute("tabindex"));
  ["submit", "reveal", "dontknow"].forEach((id) => { const el = document.getElementById(id); if (el) el.remove(); });
  const mastery = (r.mastery || []).map((m) => `<li>${esc(m.topic_name)}: ${chip(m.old_level)} &#8594; ${chip(m.new_level)}${m.next_review ? ` <span class="muted">next review ${esc(fmtDate(m.next_review))}</span>` : ""}</li>`).join("");
  document.getElementById("fb").innerHTML = `<div class="feedback">${feedbackHtml(q, r)}
    ${mastery ? `<h4>Your mastery</h4><ul class="small">${mastery}</ul>` : ""}
    ${r.follow_up_added ? `<div class="notice info">Next comes a fresh question testing the same principle in a different context.</div>` : ""}
    <div class="row"><button class="primary" id="nextq">${r.is_last && !r.follow_up_added ? "Finish and see results" : "Next question"}</button></div></div>`;
  document.getElementById("nextq").addEventListener("click", async () => {
    try {
      const n = await post(`/api/sessions/${S.id}/next`);
      if (n.status !== "active") return go(`#/results/${S.id}`);
      renderQuestion(n);
      window.scrollTo(0, 0);
    } catch (e) { toast(e.message); }
  });
  // Focus the next button without scrolling, so the feedback above it stays in view.
  document.getElementById("nextq").focus({ preventScroll: true });
}

// ------------------------------------------------------------------ results and review
async function viewResults(id) {
  setNav("practice");
  stopTimer();
  const state = await api(`/api/sessions/${id}`);
  if (state.status === "active") return go(`#/session/${id}`);
  const rv = await api(`/api/sessions/${id}/review`);
  const S = rv.session, R = S.result || { percent: 0, total: 0, by_domain: {}, by_objective: {}, by_type: {} };
  const ret = sessionStorage.getItem(`return-${id}`);
  const F = rv.first_seen || { n: 0 };
  // Wrong answers first, each group kept in question order, so the ones to work through are at the top.
  const items = [...rv.items].sort((a, b) => (a.feedback.correct - b.feedback.correct) || (a.index - b.index));
  const wrong = items.filter((it) => !it.feedback.correct).length, flagged = items.filter((it) => it.flagged).length;
  view.innerHTML = `
    <h1>${esc(S.title)}</h1>
    <p class="muted">${esc(S.label)} ${S.status === "abandoned" ? "(ended early)" : "completed"}.</p>
    <div class="grid three">
      <div class="card"><div class="stat">${R.percent}%</div><div class="statlabel">${R.correct ?? 0} fully correct of ${R.total}</div></div>
      <div class="card"><div class="stat">${F.n ? `${F.percent}%` : "-"}</div><div class="statlabel">${F.n ? `on the ${F.n} question(s) new to you (${F.correct} fully correct)` : "no questions here were new to you"}</div></div>
      <div class="card"><div class="stat">${Math.round((R.elapsed_sec || 0) / 60)} min</div><div class="statlabel">time taken${R.time_limit_sec ? ` of ${R.time_limit_sec / 60}` : ""}</div>
        <div class="row" style="margin-top:8px">${ret ? `<a class="btn primary" href="${esc(ret)}">Back to the lesson</a>` : ""}<a class="btn" href="#/dashboard">Dashboard</a></div></div>
    </div>
    <p class="small muted">The score on new questions is the better guide to the real exam, because questions answered before score higher when they are remembered.${S.kind === "mock" ? " Questions seen only in an abandoned mock still count as new, because nothing was recorded." : ""}</p>
    ${R.note ? `<div class="notice info">${esc(R.note)}${S.kind === "diagnostic" ? " This diagnostic shows where to start; it is not a measure of exam readiness. Your plan has been adjusted to your results." : ""}</div>` : ""}
    <h2 style="margin-top:22px" id="review">Review: ${wrong} wrong${flagged ? `, ${flagged} flagged` : ""}</h2>
    <p class="small muted">Wrong answers are listed first and have already lowered the affected mastery levels and scheduled reviews.${R.unanswered ? ` ${R.unanswered} unanswered question(s) count as wrong in the score but do not affect mastery.` : ""}</p>
    <div class="row" role="group" aria-label="Show">
      <button data-filter="all">All (${items.length})</button><button data-filter="wrong" class="primary">Wrong only (${wrong})</button>
      ${flagged ? `<button data-filter="flagged">Flagged (${flagged})</button>` : ""}<button data-filter="new">New to you (${items.filter((it) => it.first_seen).length})</button>
    </div>
    ${S.kind === "mock" ? (rv.reviewed ? `<p><span class="chip good">Marked as reviewed</span></p>` : `<p><button id="mark-reviewed">I have worked through every incorrect answer</button></p>`) : ""}
    ${items.map((it) => `<details class="review-item" data-wrong="${it.feedback.correct ? 0 : 1}" data-flagged="${it.flagged ? 1 : 0}" data-new="${it.first_seen ? 1 : 0}" ${it.feedback.correct ? "" : "open"}><summary>Q${it.index + 1}. ${it.feedback.correct ? "&#10003;" : "&#10007;"} Objective ${esc(it.feedback.objective_id)} ${it.first_seen ? '<span class="chip info">new to you</span>' : ""} ${it.flagged ? '<span class="chip warn">flagged</span>' : ""}</summary>
      <div class="prose">${it.question.stem_html}</div><div class="feedback">${feedbackHtml(it.question, it.feedback)}</div></details>`).join("")}
    <details style="margin-top:22px"><summary><strong>Score by domain and objective</strong></summary>
    <div class="grid two" style="margin-top:12px">
      <div class="card"><h2>By domain</h2>${Object.entries(R.by_domain).map(([d, v]) => `<div class="spread small"><span>Domain ${esc(d)}</span><span>${v.percent}% (${v.n})</span></div>${bar(v.percent)}`).join("") || "<p class='muted'>None</p>"}</div>
      <div class="card"><h2>By objective</h2><table><tbody>${Object.entries(R.by_objective).map(([o, v]) => `<tr><td>${esc(o)}</td><td>${v.percent}%</td><td class="muted">${v.n} q</td></tr>`).join("")}</tbody></table></div>
    </div></details>`;
  const applyFilter = (f) => {
    view.querySelectorAll("[data-filter]").forEach((b) => b.classList.toggle("primary", b.dataset.filter === f));
    view.querySelectorAll(".review-item").forEach((d) => {
      d.hidden = f !== "all" && d.dataset[f] !== "1";
    });
  };
  on("[data-filter]", "click", (e) => applyFilter(e.currentTarget.dataset.filter));
  applyFilter(wrong ? "wrong" : "all");
  const mr = document.getElementById("mark-reviewed");
  if (mr) mr.addEventListener("click", async () => {
    try { await post(`/api/sessions/${id}/reviewed`); toast("Marked as reviewed."); viewResults(id); } catch (e) { toast(e.message); }
  });
}

// ------------------------------------------------------------------ practice
function weakCard(o) {
  const topics = o.weak_topics.map((t) => `<li>${esc(t.name)} <span class="small muted">${pct(t.accuracy)} on ${t.attempts} first answer${t.attempts === 1 ? "" : "s"}, ${esc(t.label)}${t.lapses ? `, ${t.lapses} lapse${t.lapses === 1 ? "" : "s"}` : ""}</span></li>`).join("");
  const conf = o.confusions.map((c, i) => `<div class="spread"><span class="small">Often mixed up: ${esc(c.tags.map((t) => t.replace(/-/g, " ")).join(" vs "))} (${c.count} times)</span>
    <button data-contrast="${i}" data-obj="${esc(o.id)}">Contrast drill</button></div>`).join("");
  return `<div class="card"><div class="spread"><h2>Objective ${esc(o.id)}</h2></div>
    <p>${esc(o.title)}</p>
    <p class="small muted">${o.accuracy == null ? "No first attempts yet" : `${pct(o.accuracy)} on ${o.first_attempts} first answer${o.first_attempts === 1 ? "" : "s"}`}${o.mock ? `. Latest full mock: ${pct(o.mock.percent / 100)} on ${o.mock.n} question${o.mock.n === 1 ? "" : "s"} (too few to rank on)` : ""}</p>
    ${topics ? `<ul class="small">${topics}</ul>` : ""}${conf}
    <div class="row" style="margin-top:12px"><button class="primary" data-practise-weak="${esc(o.id)}">Practise this objective</button>
    ${o.lessons.map((l) => `<a class="btn" href="#/lesson/${esc(l)}">Open lesson ${esc(l)}</a>`).join("")}</div></div>`;
}
async function viewWeak() {
  setNav("weak");
  const w = await api("/api/weak-areas");
  const weak = w.objectives.filter((o) => o.state === "weak");
  const ok = w.objectives.filter((o) => o.state === "ok");
  const fresh = w.objectives.filter((o) => o.state === "not_started" || o.state === "thin");
  view.innerHTML = `<h1>Weak areas</h1>
    <p class="muted">Objectives ranked by your first attempts at each question, because repeats score about 20 points higher. The ${pct(w.weak_line)} line is this app's own heuristic, not a pass mark, and with few answers it moves a lot after each session. The objective number matches the official SY0-701 outline, so you can look it up in any course.</p>
    ${w.pbq.length ? `<div class="card"><div class="spread"><h2>Performance-based questions</h2><button data-act="pbq_practice">Practise 4 PBQs</button></div>
      <table><tbody>${w.pbq.map((p) => `<tr><td>${esc(TYPE_LABELS[p.qtype] || p.qtype)}</td><td>${pct(p.accuracy)}</td><td class="muted">${p.first_attempts} first answers</td></tr>`).join("")}</tbody></table></div>` : ""}
    <h2 style="margin-top:20px">Needs work (${weak.length})</h2>
    <p class="small muted">Start with the first five. They are the lowest scores.</p>
    <div class="grid two">${weak.slice(0, 5).map((o) => weakCard(o)).join("") || `<p class="muted">Nothing is below the line yet.</p>`}</div>
    ${weak.length > 5 ? `<details style="margin-top:16px"><summary>More below the line (${weak.length - 5})</summary>
      <div class="grid two" style="margin-top:12px">${weak.slice(5).map((o) => weakCard(o)).join("")}</div></details>` : ""}
    <h2 style="margin-top:20px">Not started or too few answers (${fresh.length})</h2>
    <p class="small muted">Under ${w.min_n} first answers is too thin to call weak or fine.</p>
    <p class="small">${fresh.map((o) => `${esc(o.id)} ${esc(o.title)} <span class="muted">(${o.first_attempts} answer${o.first_attempts === 1 ? "" : "s"})</span>`).join("<br>") || "Every objective has enough answers."}</p>
    <details style="margin-top:20px"><summary>Above the line (${ok.length})</summary>
      <table><tbody>${ok.map((o) => `<tr><td>${esc(o.id)}</td><td>${esc(o.title)}</td><td>${pct(o.accuracy)}</td><td class="muted">${o.first_attempts} first answers</td></tr>`).join("")}</tbody></table></details>`;
  wireActivityButtons();
  on("[data-practise-weak]", "click", async (e) => {
    try { const r = await post("/api/sessions", { kind: "practice", objectives: [e.currentTarget.dataset.practiseWeak], n: 10 }); go(`#/session/${r.session_id}`); } catch (err) { toast(err.message); }
  });
  on("[data-contrast]", "click", async (e) => {
    const o = weak.find((x) => x.id === e.currentTarget.dataset.obj);
    const c = o && o.confusions[Number(e.currentTarget.dataset.contrast)];
    if (!c) return;
    try { const r = await post("/api/sessions", { kind: "contrast", tags: c.tags }); go(`#/session/${r.session_id}`); } catch (err) { toast(err.message); }
  });
}

async function viewUnseen() {
  setNav("unseen");
  const u = await api("/api/unseen");
  const rows = u.objectives;
  view.innerHTML = `<h1>Unseen questions</h1>
    <p class="muted">Practice questions you have never answered. Questions held back for mock exams are not counted here, so they stay fresh for the mocks.</p>
    <div class="card"><div class="spread"><div><h2>${u.unseen} of ${u.total} unseen</h2>
      <p class="small muted">Performance-based questions: ${u.pbq.unseen} of ${u.pbq.total} unseen.</p></div>
      <div class="row"><button class="primary" id="all10" ${u.unseen ? "" : "disabled"}>Practise 10 unseen, mixed</button>
      <button id="all20" ${u.unseen ? "" : "disabled"}>Practise 20 unseen, mixed</button></div></div></div>
    <div class="card" style="margin-top:16px"><table><thead><tr><th>Objective</th><th>Unseen</th><th></th></tr></thead><tbody>
      ${rows.map((o) => `<tr><td>${esc(o.id)} ${esc(o.title)}</td><td>${o.unseen} of ${o.total}</td>
        <td><button data-unseen-obj="${esc(o.id)}" ${o.unseen ? "" : "disabled"}>Practise ${Math.min(10, o.unseen) || 0}</button></td></tr>`).join("")}
    </tbody></table></div>`;
  const start = async (body) => {
    try { const r = await post("/api/sessions", { kind: "practice", unseen_only: true, ...body }); go(`#/session/${r.session_id}`); } catch (err) { toast(err.message); }
  };
  document.getElementById("all10").addEventListener("click", () => start({ n: 10 }));
  document.getElementById("all20").addEventListener("click", () => start({ n: 20 }));
  on("[data-unseen-obj]", "click", (e) => start({ objectives: [e.currentTarget.dataset.unseenObj], n: 10 }));
}

async function viewExamDay() {
  setNav("examday");
  const s = await api("/api/exam-day-sheet");
  view.innerHTML = `<h1>Exam day sheet</h1><div class="card prose">${s.html}</div>`;
}

function loadKnownAcronyms() {
  try { return new Set(JSON.parse(localStorage.getItem("knownAcronyms") || "[]")); } catch { return new Set(); }
}
function saveKnownAcronyms(known) {
  try { localStorage.setItem("knownAcronyms", JSON.stringify([...known])); } catch { /* the page still works without saving */ }
}
async function viewAcronyms() {
  setNav("acronyms");
  const d = await api("/api/acronym-study");
  if (!d.official_ready) {
    view.innerHTML = `<h1>Acronyms</h1><div class="card"><p>Not downloaded yet. Run <code>python scripts/fetch_official.py</code> while online to add CompTIA's acronym list.</p></div>`;
    return;
  }
  const known = loadKnownAcronyms();
  const heading = { 1: "Tier 1: met often in your questions", 2: "Tier 2: seen once or twice", 3: "Tier 3: not in your questions, read once" };
  const draw = (onlyUnknown) => {
    const left = d.rows.filter((r) => !known.has(r.acronym)).length;
    view.innerHTML = `<h1>Acronyms</h1>
      <p class="muted">CompTIA's official SY0-701 acronym list, in the order worth learning it. The exam shows acronyms bare, so learn what each one does, not the spelling letter by letter. Tick a row when you can explain it without looking. Ticks are saved in this browser.</p>
      <div class="card spread"><span><strong>${d.rows.length - left} of ${d.rows.length} ticked</strong></span>
        <a class="btn" href="#/acronymquiz">Quiz yourself, 10 at a time</a>
        <label class="small"><input type="checkbox" id="unknown-only" ${onlyUnknown ? "checked" : ""}> Show only the ones not ticked</label></div>
      ${[1, 2, 3].map((t) => {
        const rows = d.rows.filter((r) => r.tier === t && (!onlyUnknown || !known.has(r.acronym)));
        return `<h2 style="margin-top:20px">${heading[t]} (${rows.length})</h2>
          <div class="table-wrap"><table><tbody>${rows.map((r) => `<tr><td style="width:3rem"><input type="checkbox" data-acr="${esc(r.acronym)}" aria-label="I can explain ${esc(r.acronym)}" ${known.has(r.acronym) ? "checked" : ""}></td>
            <th style="width:22%">${esc(r.acronym)}</th><td>${esc(r.expansion)}</td><td class="muted small">${t === 3 ? "" : `${r.questions} question${r.questions === 1 ? "" : "s"}`}</td></tr>`).join("")}</tbody></table></div>`;
      }).join("")}`;
    on("[data-acr]", "change", (e) => {
      const a = e.currentTarget.dataset.acr;
      if (e.currentTarget.checked) known.add(a); else known.delete(a);
      saveKnownAcronyms(known);
      const tally = view.querySelector(".card strong");
      if (tally) tally.textContent = `${d.rows.filter((r) => known.has(r.acronym)).length} of ${d.rows.length} ticked`;
    });
    document.getElementById("unknown-only").addEventListener("change", (e) => draw(e.currentTarget.checked));
  };
  draw(false);
}

// Acronym quiz: sets of ten that work through the whole official list before any acronym comes round again.
// Kept in this browser only. It never touches mastery, revision or readiness.
function loadDeckState(rows) {
  try { return deck.normalise(JSON.parse(localStorage.getItem("acronymQuiz") || "null"), rows); } catch { return deck.newState(rows); }
}
function saveDeckState(state) {
  try { localStorage.setItem("acronymQuiz", JSON.stringify(state)); } catch { /* the quiz still works without saving */ }
}
async function viewAcronymQuiz() {
  setNav("acronyms");
  const d = await api("/api/acronym-study");
  if (!d.official_ready) {
    view.innerHTML = `<h1>Acronym quiz</h1><div class="card"><p>Not downloaded yet. Run <code>python scripts/fetch_official.py</code> while online to add CompTIA's acronym list.</p></div><p><a href="#/acronyms">Back to the acronym list</a></p>`;
    return;
  }
  const rows = d.rows.map((r) => ({ acronym: r.acronym, expansion: r.expansion }));
  const state = loadDeckState(rows);
  const covered = () => rows.length - state.queue.length;
  const back = `<a href="#/acronyms">Back to the acronym list</a>`;
  const startScreen = () => {
    view.innerHTML = `<h1>Acronym quiz</h1>
      <p class="muted">Ten acronyms at a time, each with four possible meanings. Every acronym on CompTIA's official list comes up once before any comes round again, then the order is reshuffled. This does not change your mastery or readiness numbers.</p>
      <div class="card stack"><div><span class="stat">${covered()} of ${rows.length}</span> <span class="statlabel">covered in round ${state.round}</span></div>
        <div><button class="primary big" id="start-set">Start the next 10</button></div></div><p>${back}</p>`;
    document.getElementById("start-set").addEventListener("click", () => { deck.startSet(state, rows); saveDeckState(state); showQuestion(); });
  };
  const showQuestion = () => {
    const set = state.current;
    const i = set.items.findIndex((x) => x.picked === null);
    if (i < 0) return summary();
    const item = set.items[i];
    view.innerHTML = `<div class="question"><p class="muted small">Question ${i + 1} of ${set.items.length}</p>
      <h1 style="margin-bottom:4px">${esc(item.acronym)}</h1><p>What does this stand for?</p>
      <ul class="options">${item.options.map((o, k) => `<li><label class="option" data-opt="${k}"><input type="radio" name="opt" value="${k}"><span class="letter">${"ABCD"[k]}.</span><span class="text">${esc(o)}</span></label></li>`).join("")}</ul>
      <div id="aq-feedback" aria-live="polite"></div></div>`;
    on(".option input", "change", (e) => {
      const k = Number(e.currentTarget.value);
      const right = deck.answer(state, i, item.options[k]);
      saveDeckState(state);
      view.querySelectorAll(".option").forEach((l) => {
        const o = item.options[Number(l.dataset.opt)];
        l.querySelector("input").disabled = true;
        if (o === item.correct) l.classList.add("is-correct"); else if (Number(l.dataset.opt) === k) l.classList.add("is-wrong");
      });
      const last = i === set.items.length - 1;
      document.getElementById("aq-feedback").innerHTML = `<p>${right ? "Correct." : `Not quite. ${esc(item.acronym)} is ${esc(item.correct)}.`}</p>
        <button class="primary" id="aq-next">${last ? "See the result" : "Next"}</button>`;
      const next = document.getElementById("aq-next");
      next.addEventListener("click", showQuestion);
      next.focus();
    });
  };
  const summary = () => {
    const set = state.current;
    const missed = set.items.filter((x) => x.picked !== x.correct);
    view.innerHTML = `<h1>Set done</h1>
      <div class="card"><span class="stat">${deck.score(set)} of ${set.items.length}</span> <span class="statlabel">right. ${covered()} of ${rows.length} covered in round ${state.round}.</span></div>
      ${missed.length ? `<div class="card" style="margin-top:16px"><h2>To go over</h2><div class="table-wrap"><table><tbody>${missed.map((x) => `<tr><th style="width:22%">${esc(x.acronym)}</th><td>${esc(x.correct)}</td></tr>`).join("")}</tbody></table></div></div>` : `<p>No misses in this set.</p>`}
      <p style="margin-top:16px"><button class="primary big" id="again">Start the next 10</button></p><p>${back}</p>`;
    document.getElementById("again").addEventListener("click", () => { deck.startSet(state, rows); saveDeckState(state); showQuestion(); });
  };
  if (state.current) showQuestion(); else startScreen();
}

// Challenge set: harder questions you run yourself. The server marks each answer but stores nothing, and your
// progress through the set stays in this browser, so it never touches mocks, practice, mastery or readiness.
function loadChallengeResults() {
  try { const r = JSON.parse(localStorage.getItem("challengeResults") || "{}"); return r && typeof r === "object" ? r : {}; } catch { return {}; }
}
function saveChallengeResults(r) {
  try { localStorage.setItem("challengeResults", JSON.stringify(r)); } catch { /* the set still works without saving */ }
}
async function viewChallenge() {
  setNav("challenge");
  const set = await api("/api/challenge-set");
  const results = loadChallengeResults();
  const ids = new Set(set.questions.map((q) => q.id));
  Object.keys(results).forEach((k) => { if (!ids.has(k)) delete results[k]; });
  const remaining = () => set.questions.filter((q) => !results[q.id]);
  const right = () => Object.values(results).filter((r) => r.correct).length;
  const back = `<a href="#/dashboard">Back to the dashboard</a>`;
  const startScreen = () => {
    const done = set.total - remaining().length;
    view.innerHTML = `<h1>Challenge set</h1>
      <p class="muted">${set.total} harder questions for you to work through yourself. Many have two close options, mix two topics, or lean on risk, business continuity and governance. They are kept apart from the mock exams and practice, and your answers here do not change your mastery, revision or readiness numbers. Progress is saved in this browser only.</p>
      <div class="card stack"><div><span class="stat">${done} of ${set.total}</span> <span class="statlabel">answered, ${right()} right</span></div>
        <div class="row">${remaining().length ? `<button class="primary big" id="ch-go">${done ? "Continue" : "Start"}</button>` : ""}
        ${done ? `<button id="ch-reset">Start again</button>` : ""}</div></div><p>${back}</p>`;
    const go1 = document.getElementById("ch-go"); if (go1) go1.addEventListener("click", showQuestion);
    const rs = document.getElementById("ch-reset");
    if (rs) rs.addEventListener("click", () => { Object.keys(results).forEach((k) => delete results[k]); saveChallengeResults(results); startScreen(); });
  };
  const showQuestion = () => {
    const todo = remaining();
    if (!todo.length) return summary();
    const q = todo[0];
    const multi = q.select > 1;
    const n = set.total - todo.length + 1;
    view.innerHTML = `<div class="question"><p class="muted small">Challenge question ${n} of ${set.total}</p>
      <div class="prose">${q.stem_html}</div>
      ${multi ? `<p class="small"><strong>Select ${q.select}.</strong></p>` : ""}
      <ul class="options">${q.options.map((o, i) => `<li><label class="option" data-key="${esc(o.key)}"><input type="${multi ? "checkbox" : "radio"}" name="opt" value="${esc(o.key)}"><span class="letter">${"ABCDEF"[i]}.</span><span class="text">${o.html}</span></label></li>`).join("")}</ul>
      <p><button class="primary" id="ch-check" disabled>Check answer</button></p><div id="ch-feedback" aria-live="polite"></div></div>`;
    const boxes = [...view.querySelectorAll(".option input")];
    const chosen = () => boxes.filter((b) => b.checked).map((b) => b.value);
    boxes.forEach((b) => b.addEventListener("change", () => {
      view.querySelectorAll(".option").forEach((l) => l.classList.toggle("selected", l.querySelector("input").checked));
      document.getElementById("ch-check").disabled = chosen().length !== q.select;
    }));
    document.getElementById("ch-check").addEventListener("click", async (e) => {
      const btn = e.currentTarget; btn.disabled = true;
      try {
        const r = await post("/api/challenge-set/check", { id: q.id, choices: chosen() });
        results[q.id] = { correct: r.correct, objective: r.objective_id };
        saveChallengeResults(results);
        boxes.forEach((b) => { b.disabled = true; });
        r.options.forEach((o) => {
          const label = view.querySelector(`.option[data-key="${o.key}"]`);
          label.classList.remove("selected");
          if (o.correct) label.classList.add("is-correct"); else if (r.chosen.includes(o.key)) label.classList.add("is-wrong");
          label.parentElement.insertAdjacentHTML("beforeend", `<div class="small muted" style="margin:4px 0 0 2.6em">${o.rationale_html}</div>`);
        });
        const last = remaining().length === 0;
        document.getElementById("ch-feedback").innerHTML = `<div class="card"><p><strong>${r.correct ? "Correct." : "Not quite."}</strong> <span class="muted small">${esc(r.objective_id)} ${esc(r.objective_title)}</span></p>
          <div class="prose">${r.explanation_html}</div><p class="small"><strong>Principle:</strong> ${esc(r.teaching_point)}</p></div>
          <p><button class="primary" id="ch-next">${last ? "See the result" : "Next"}</button></p>`;
        const nx = document.getElementById("ch-next"); nx.addEventListener("click", showQuestion); nx.focus();
      } catch (err) { toast(err.message); btn.disabled = false; }
    });
  };
  const summary = () => {
    const missed = Object.entries(results).filter(([, r]) => !r.correct);
    view.innerHTML = `<h1>Challenge set done</h1>
      <div class="card"><span class="stat">${right()} of ${set.total}</span> <span class="statlabel">right on the first and only try</span></div>
      ${missed.length ? `<p class="small muted" style="margin-top:12px">Missed, by objective: ${esc([...new Set(missed.map(([, r]) => r.objective))].sort().join(", "))}. Go back to those lessons, then start again to retry the whole set.</p>` : `<p>No misses.</p>`}
      <p style="margin-top:16px"><button id="ch-reset2">Start again</button></p><p>${back}</p>`;
    document.getElementById("ch-reset2").addEventListener("click", () => { Object.keys(results).forEach((k) => delete results[k]); saveChallengeResults(results); startScreen(); });
  };
  if (!set.total) { view.innerHTML = `<h1>Challenge set</h1><p class="muted">No challenge questions are loaded.</p><p>${back}</p>`; return; }
  startScreen();
}

// Short animated slideshows for the topics that trip people up most. Each is a page in static/walkthrough/.
const WALKTHROUGHS = [
  ["firewall", "firewall rules, a worked example"], ["pki", "certificates and PKI"], ["federation", "SAML, OAuth and OpenID Connect"],
  ["zerotrust", "Zero Trust, control plane and data plane"], ["risk", "risk management, in order"],
];

async function viewPractice() {
  setNav("practice");
  const c = await api("/api/curriculum");
  view.innerHTML = `<h1>Practice</h1>
    <p class="muted">Practice never moves your place in the main curriculum.</p>
    <div class="grid two">
      <div class="card"><h2>Quick sessions</h2><div class="stack">
        <div class="spread"><span>Weak-area remediation (15 questions)</span><button data-act="remediation">Start</button></div>
        <div class="spread"><span>Cumulative mixed quiz (20 questions)</span><button data-act="cumulative_quiz">Start</button></div>
        <div class="spread"><span>End-of-day quiz (10 questions)</span><button data-act="daily_quiz">Start</button></div>
        <div class="spread"><span>Performance-based practice (4 PBQs)</span><button data-act="pbq_practice">Start</button></div>
        ${WALKTHROUGHS.map(([file, title]) => `<div class="spread"><span>Slideshow: ${esc(title)}</span><a class="btn" href="/static/walkthrough/${file}.html" target="_blank" rel="noopener">Watch</a></div>`).join("")}
        <div class="spread"><span>Contrast drill for concepts you confuse</span><button data-act="contrast">Start</button></div>
        <div class="spread"><span>Quick recall: short term-style questions (10 questions)</span><button id="quick-recall">Start</button></div>
        ${c.domains.map((d) => `<div class="spread"><span>Domain ${esc(d.id)} assessment (20 questions)</span><button data-act="domain_quiz" data-ref="${esc(d.id)}">Start</button></div>`).join("")}
      </div></div>
      <div class="card"><h2>Build a topic quiz</h2>
        <div class="field"><label for="objs">Objectives (choose one or more)</label>
          <select id="objs" multiple size="12" style="width:100%">${c.domains.map((d) => `<optgroup label="${esc(d.id)}. ${esc(d.name)}">${d.objectives.map((o) => `<option value="${esc(o.id)}">${esc(o.id)} ${esc(o.title)}</option>`).join("")}</optgroup>`).join("")}</select></div>
        <div class="row"><div class="field"><label for="n">Questions</label><input id="n" type="number" min="3" max="40" value="10"></div>
          <div class="field"><label for="diff">Difficulty</label><select id="diff"><option value="">Adaptive</option><option value="1">1 (recognise)</option><option value="2">2 (apply)</option><option value="3">3 (discriminate)</option></select></div></div>
        <label class="small"><input type="checkbox" id="qr"> Short term-style questions only</label>
        <button class="primary" id="build">Start quiz</button></div>
    </div>`;
  wireActivityButtons();
  document.getElementById("quick-recall").addEventListener("click", async () => {
    try { const r = await post("/api/sessions", { kind: "practice", quick_recall: true, n: 10 }); go(`#/session/${r.session_id}`); } catch (e) { toast(e.message); }
  });
  document.getElementById("build").addEventListener("click", async () => {
    const objs = [...document.getElementById("objs").selectedOptions].map((o) => o.value);
    if (!objs.length) return toast("Choose at least one objective.");
    const diff = document.getElementById("diff").value;
    try {
      const r = await post("/api/sessions", { kind: "practice", objectives: objs, n: Number(document.getElementById("n").value), difficulty: diff ? Number(diff) : null, quick_recall: document.getElementById("qr").checked });
      go(`#/session/${r.session_id}`);
    } catch (e) { toast(e.message); }
  });
}

// ------------------------------------------------------------------ revision
async function viewRevision() {
  setNav("revision");
  const r = await api("/api/review/status");
  const max = Math.max(1, ...r.upcoming.map((x) => x.count));
  view.innerHTML = `<h1>Revision</h1>
    <p class="muted">Each sub-objective you have answered questions on is scheduled for review: the next day, then 3 days, then a week, then longer intervals while you keep answering correctly. A wrong answer brings it back the next day.</p>
    <div class="card"><div class="spread"><h2>${r.due.length} sub-objective(s) due</h2><button class="primary" data-act="review" ${r.due.length ? "" : "disabled"}>Start spaced review</button></div>
      ${r.due.length ? `<table><thead><tr><th>Sub-objective</th><th>Mastery</th><th>Due</th></tr></thead><tbody>${r.due.map((d) => `<tr><td>${esc(r.topic_names[d.topic_id])}</td><td>${chip(d.level)}</td><td>${d.overdue_days ? `<span class="chip bad">${d.overdue_days} day(s) overdue</span>` : "today"}</td></tr>`).join("")}</tbody></table>` : `<p class="muted">Nothing is due today.</p>`}</div>
    <div class="card" style="margin-top:16px"><h2>Next 14 days</h2><div class="mini-bars">${r.upcoming.map((x) => `<div style="height:${(x.count / max) * 100}%"><span>${x.count}</span></div>`).join("")}</div>
      <div class="mini-labels">${r.upcoming.map((x) => `<span>${esc(new Date(x.date + "T12:00:00").getDate())}</span>`).join("")}</div></div>
    <div class="card" style="margin-top:16px"><h2>Concepts you have confused</h2>
      ${r.confusions.length ? `<table><thead><tr><th>You chose</th><th>Correct concept</th><th>Times</th><th></th></tr></thead><tbody>${r.confusions.map((p) => `<tr><td>${esc(p.chosen_label)}</td><td>${esc(p.correct_label)}</td><td>${p.count}</td><td>${p.count >= 2 ? `<button data-contrast="${esc(p.chosen)}|${esc(p.correct)}">Contrast drill</button>` : `<span class="small muted">drill after 2</span>`}</td></tr>`).join("")}</tbody></table>` : `<p class="muted">None recorded yet.</p>`}</div>`;
  wireActivityButtons();
  on("[data-contrast]", "click", async (e) => {
    const [chosen, correct] = e.currentTarget.dataset.contrast.split("|");
    try { const s = await post("/api/sessions", { kind: "contrast", chosen, correct }); go(`#/session/${s.session_id}`); } catch (err) { toast(err.message); }
  });
}

// ------------------------------------------------------------------ mocks
async function viewMocks() {
  setNav("mocks");
  const [list, tech] = await Promise.all([api("/api/sessions?kind=mock"), api("/api/exam-technique").catch(() => null)]);
  const done = list.filter((s) => s.status === "completed");
  view.innerHTML = `<h1>Mock exams</h1>
    <div class="card"><p>A full mock has 90 questions in 90 minutes, weighted by the official domain percentages (12/22/18/28/20), with performance-based questions first. The real exam has a maximum of 90 questions in 90 minutes and reports a scaled score from 100 to 900 (750 to pass). <strong>Your mock percentage is not a scaled score.</strong></p>
      <p class="small muted">This is a text simulation and does not reproduce CompTIA's testing interface. Answers are hidden until you submit, you can flag and revisit questions, and the timer submits automatically at zero.</p>
      <div class="row"><button class="primary" data-act="mock" data-ref="full">Start full mock (90 questions, 90 minutes)</button><button data-act="mock" data-ref="half">Start half mock (45 questions, 45 minutes)</button><button data-act="mock" data-ref="unseen">Start full mock, only questions you have never seen</button></div></div>
    <div class="card" style="margin-top:16px"><h2>History</h2>
      ${done.length ? `<table><thead><tr><th>Date</th><th>Mock</th><th>Score</th><th>New to you</th>${["1", "2", "3", "4", "5"].map((d) => `<th>D${d}</th>`).join("")}<th></th></tr></thead><tbody>
      ${done.map((m) => `<tr><td>${esc(fmtDate(m.completed_at))}</td><td>${esc(m.title)}</td><td>${m.result.percent}%</td><td>${m.first_seen && m.first_seen.n ? `${m.first_seen.percent}% <span class="muted small">of ${m.first_seen.n}</span>` : "-"}</td>${["1", "2", "3", "4", "5"].map((d) => `<td>${m.result.by_domain[d] ? m.result.by_domain[d].percent + "%" : "-"}</td>`).join("")}<td><a href="#/results/${m.id}">Review</a></td></tr>`).join("")}</tbody></table>` : `<p class="muted">No mocks completed yet.</p>`}</div>
    ${tech ? `<div class="card" style="margin-top:16px" id="technique"><h2>Exam technique</h2><div class="prose">${tech.html}</div></div>` : ""}`;
  wireActivityButtons();
}

// ------------------------------------------------------------------ analytics
function lineChart(points) {
  if (points.length < 2) return `<p class="muted small">Complete more sessions to see a trend.</p>`;
  const w = 600, h = 170, pad = 28;
  const xs = (i) => pad + (i * (w - 2 * pad)) / (points.length - 1);
  const ys = (v) => h - pad - (v / 100) * (h - 2 * pad);
  const path = points.map((p, i) => `${i ? "L" : "M"}${xs(i).toFixed(1)},${ys(p.v).toFixed(1)}`).join(" ");
  return `<svg class="chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="Score trend"><line class="axis" x1="${pad}" y1="${h - pad}" x2="${w - pad}" y2="${h - pad}"/><line class="axis" x1="${pad}" y1="${pad}" x2="${pad}" y2="${h - pad}"/>
    ${[0, 50, 100].map((v) => `<text x="2" y="${ys(v) + 4}">${v}%</text>`).join("")}<path class="line" d="${path}"/>${points.map((p, i) => `<circle class="dot" cx="${xs(i)}" cy="${ys(p.v)}" r="3"><title>${esc(p.label)}: ${p.v}%</title></circle>`).join("")}</svg>`;
}
async function viewAnalytics() {
  setNav("analytics");
  const a = await api("/api/analytics");
  const r = a.readiness;
  const confLabel = { 1: "Guessing", 2: "Unsure", 3: "Sure" };
  view.innerHTML = `<h1>Progress</h1>
    <div class="card"><h2>Readiness estimate: ${esc(r.label)}</h2>
      <dl class="kv small"><dt>Syllabus at Practising+ (weighted)</dt><dd>${pct(r.coverage_practising)}</dd>
      <dt>Recent accuracy by domain</dt><dd>${Object.entries(r.domain_accuracy).map(([d, v]) => `D${esc(d)} ${pct(v)}`).join(" &middot; ")}</dd>
      <dt>Hard-question accuracy</dt><dd>${pct(r.hard_accuracy)}</dd><dt>Retention on spaced reviews</dt><dd>${pct(r.retention_accuracy)}</dd>
      <dt>Full mocks</dt><dd>${r.mock_scores.map((s) => pct(s)).join(", ") || "none"}</dd></dl>
      <ul class="small">${r.reasons.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
      ${r.weak_objectives.length ? `<p class="small"><strong>Objectives still weak:</strong> ${r.weak_objectives.map(esc).join(", ")}</p>` : ""}
      <p class="small muted">${esc(r.disclaimer)}</p></div>
    <div class="card" style="margin-top:16px"><h2>Score trend</h2>${lineChart(a.history.filter((h) => h.percent != null).map((h) => ({ v: h.percent, label: h.title })))}</div>
    <div class="card" style="margin-top:16px"><h2>Mastery by objective</h2>
      <details><summary class="small">How mastery levels are earned</summary><p class="small muted">A level counts repeats and spaced reviews, which are partly remembered. First try counts only questions you answered for the first time, so it is the better guide to the real exam. When the two disagree, trust First try.</p><ul class="small">${Object.entries(a.criteria).map(([k, v]) => `<li>${chip(Number(k))} ${esc(v)}</li>`).join("")}</ul></details>
      ${a.objectives.map((o) => `<details><summary>${esc(o.id)} ${esc(o.title)} ${chip(o.level)} <span class="small muted">${o.attempts} answers${o.accuracy != null ? `, ${pct(o.accuracy)}` : ""}${o.first_try.n ? `; first try ${pct(o.first_try.accuracy)} of ${o.first_try.n}` : ""}</span></summary>
        <table><thead><tr><th>Sub-objective</th><th>Mastery</th><th>Answers</th><th>Accuracy</th><th title="Questions answered for the first time only">First try</th><th>Last</th><th>Next review</th><th>Lapses</th></tr></thead><tbody>
        ${o.topics.map((t) => `<tr><td>${esc(t.name)}</td><td>${chip(t.level)}</td><td>${t.attempts}</td><td>${pct(t.accuracy)}</td><td>${firstTryCell(t)}</td><td>${esc(t.last ? fmtDate(t.last) : "-")}</td><td>${esc(t.next_review ? fmtDate(t.next_review) : "-")}</td><td>${t.lapses}</td></tr>`).join("")}</tbody></table></details>`).join("")}</div>
    <div class="grid three" style="margin-top:16px">
      <div class="card"><h2>By question type</h2><table><tbody>${a.by_type.map((t) => `<tr><td>${esc(TYPE_LABELS[t.qtype] || t.qtype)}<br><span class="muted small">${esc(t.style)}</span></td><td>${pct(t.acc)}</td><td class="muted">${t.n}</td></tr>`).join("") || "<tr><td class='muted'>No data</td></tr>"}</tbody></table></div>
      <div class="card"><h2>By difficulty</h2><table><tbody>${a.by_difficulty.map((t) => `<tr><td>Level ${t.difficulty}</td><td>${pct(t.acc)}</td><td class="muted">${t.n}</td></tr>`).join("") || "<tr><td class='muted'>No data</td></tr>"}</tbody></table></div>
      <div class="card"><h2>Confidence calibration</h2><table><tbody>${a.by_confidence.map((t) => `<tr><td>${confLabel[t.confidence]}</td><td>${pct(t.acc)}</td><td class="muted">${t.n}</td></tr>`).join("") || "<tr><td class='muted'>No data</td></tr>"}</tbody></table>
        <p class="small muted">If "Sure" answers are often wrong, those are misconceptions worth targeting.</p></div>
    </div>
    <div class="card" style="margin-top:16px"><h2>Recent mistakes</h2>
      ${a.mistakes.length ? `<table><thead><tr><th>Date</th><th>Objective</th><th>Misconception</th><th>Principle</th></tr></thead><tbody>${a.mistakes.map((m) => `<tr><td>${esc(fmtDate(m.answered_on))}</td><td>${esc(m.objective_id)}</td><td>${esc(m.misconception || (m.confidence ? "" : "Not known"))}</td><td class="small">${esc(m.teaching_point || "")}</td></tr>`).join("")}</tbody></table>` : `<p class="muted">No mistakes recorded yet.</p>`}</div>`;
}

// ------------------------------------------------------------------ glossary and notes
async function viewGlossary(q = "") {
  setNav("glossary");
  const r = await api(`/api/search?q=${encodeURIComponent(q)}`);
  const ports = r.glossary.filter((g) => g.category === "port");
  view.innerHTML = `<h1>Notes and terms</h1>
    <form id="sf" class="row" role="search"><input id="q" type="search" placeholder="Search terms, acronyms, lessons, the guide and your notes" value="${esc(q)}" style="flex:1;min-width:240px"><button class="primary">Search</button></form>
    ${q ? `<div class="grid two" style="margin-top:16px">
      <div class="card"><h2>Lesson sections</h2>${r.lesson_sections.map((s) => `<p class="small"><a href="#/lesson/${esc(s.lesson_id)}">${esc(s.lesson_id)} ${esc(s.lesson_title)}</a>: ${esc(s.heading)}</p>`).join("") || "<p class='muted small'>No matches.</p>"}</div>
      <div class="card"><h2>Supplied guide pages</h2>${r.guide_pages.map((p) => `<p class="small"><strong>p. ${p.page}</strong> ${esc(p.snippet)}</p>`).join("") || "<p class='muted small'>No matches.</p>"}</div></div>` : ""}
    <div class="card" style="margin-top:16px"><h2>My notes</h2>
      <textarea id="newnote" placeholder="Write a note in your own words"></textarea><div class="row" style="margin:6px 0 12px"><button id="addnote">Save note</button></div>
      ${r.notes.map((n) => `<div class="card small" style="margin-bottom:6px"><div class="spread"><span class="muted">${esc(n.kind === "explanation" ? "Own-words explanation" : "Note")}${n.lesson_id ? ` &middot; <a href="#/lesson/${esc(n.lesson_id)}">${esc(n.lesson_id)}</a>` : ""} &middot; ${esc(fmtDate(n.updated_at))}</span>${n.kind === "note" ? `<button class="link" data-del="${n.id}">Delete</button>` : ""}</div>${n.prompt ? `<strong>${esc(n.prompt)}</strong><br>` : ""}${esc(n.body)}</div>`).join("") || "<p class='muted small'>No notes yet.</p>"}</div>
    <div class="card" style="margin-top:16px"><h2>Key terms from lessons (${r.terms.length})</h2><div class="table-wrap"><table><tbody>${r.terms.map((t) => `<tr><th style="width:28%">${esc(t.term)}</th><td>${esc(t.definition)} <a class="small" href="#/lesson/${esc(t.lesson_id)}">${esc(t.lesson_id)}</a></td></tr>`).join("")}</tbody></table></div></div>
    ${ports.length ? `<div class="card" style="margin-top:16px"><h2>Ports and protocols</h2><table><thead><tr><th>Protocol</th><th>Port</th><th>Notes</th></tr></thead><tbody>${ports.map((p) => `<tr><td>${esc(p.term)}</td><td>${esc(p.port)}</td><td>${esc(p.definition)}</td></tr>`).join("")}</tbody></table></div>` : ""}
    <div class="card" style="margin-top:16px"><h2>Official SY0-701 acronyms (${r.acronyms.length})</h2><p class="small muted">${r.acronyms.length ? "From the CompTIA SY0-701 Exam Objectives acronym list." : "Not downloaded yet. Run <code>python scripts/fetch_official.py</code> while online to add CompTIA's acronym list."}</p><div class="table-wrap"><table><tbody>${r.acronyms.map((a) => `<tr><th style="width:20%">${esc(a.term)}</th><td>${esc(a.definition)}</td></tr>`).join("")}</tbody></table></div></div>`;
  document.getElementById("sf").addEventListener("submit", (e) => { e.preventDefault(); viewGlossary(document.getElementById("q").value); });
  document.getElementById("addnote").addEventListener("click", async () => {
    try { await post("/api/notes", { body: document.getElementById("newnote").value }); toast("Note saved."); viewGlossary(q); } catch (e) { toast(e.message); }
  });
  on("[data-del]", "click", async (e) => {
    if (!confirm("Delete this note?")) return;
    try { await api(`/api/notes/${e.currentTarget.dataset.del}`, { method: "DELETE" }); viewGlossary(q); } catch (err) { toast(err.message); }
  });
}

// ------------------------------------------------------------------ sources
async function viewSources() {
  setNav("sources");
  const s = await api("/api/sources");
  const gaps = s.coverage.filter((c) => c.status !== "covered");
  view.innerHTML = `<h1>Sources and coverage</h1>
    <div class="card"><h2>About this app</h2>
      <p class="small">Copyright (C) 2026 Jatzo. Built by <a href="https://jatzo.co.uk/?utm_source=security-plus-study&amp;utm_medium=app" target="_blank" rel="noopener">Jatzo</a>.</p>
      <p class="small">This program is free software: you can redistribute it and change it under the GNU General Public License version 3, with additional terms that require the "Built by Jatzo" credit to stay visible. The lessons and questions are licensed under CC BY-NC-SA 4.0. It comes with no warranty. <a href="/notice" target="_blank" rel="noopener">Read the licence notice</a>.</p>
      <p class="small muted">CompTIA and Security+ are registered trademarks of CompTIA, Inc. This app is not affiliated with or endorsed by CompTIA.</p></div>
    <div class="card" style="margin-top:16px"><h2>How content is labelled</h2><ul class="small">
      <li><span class="chip good">Official</span> CompTIA SY0-701 exam objectives: the master checklist for this course.</li>
      <li><span class="chip">Supplied guide (unofficial)</span> The study guide you provided, with page references and corrections where it is inaccurate.</li>
      <li><span class="chip info">Supplementary</span> Standards bodies and reference documentation cited in lessons.</li>
      <li><span class="chip">Original</span> Lesson explanations and all ${s.question_bank.total} practice questions were written for this course. ${esc(s.question_bank.origin)}</li>
      <li><span class="chip">Yours</span> Your notes and own-words explanations.</li></ul></div>
    <div class="grid two" style="margin-top:16px">
      <div class="card"><h2>Official objectives</h2><p class="small">${esc(s.objectives_source.title)} (${esc(s.objectives_source.publisher)}), retrieved ${esc(s.objectives_source.retrieved)}.</p>
        <p class="small"><a href="${esc(s.objectives_source.url)}" target="_blank" rel="noopener noreferrer">Official PDF</a>. Local copy: <code>${esc(s.objectives_source.local_file)}</code></p></div>
      <div class="card"><h2>Exam facts (verified ${esc(s.exam_facts.verified_on)})</h2><dl class="kv small">
        <dt>Questions</dt><dd>Maximum ${s.exam_facts.max_questions}</dd><dt>Types</dt><dd>${esc(s.exam_facts.question_types)}</dd>
        <dt>Length</dt><dd>${s.exam_facts.length_minutes} minutes</dd><dt>Passing score</dt><dd>${esc(s.exam_facts.passing_score)}</dd>
        <dt>Retirement</dt><dd>${esc(s.exam_facts.retirement_english)} (English)</dd><dt>Successor</dt><dd>${esc(s.exam_facts.successor)}</dd></dl>
        <p class="small"><a href="${esc(s.exam_facts.verified_from)}" target="_blank" rel="noopener noreferrer">CompTIA Security+ V7 page</a></p></div></div>
    <div class="card" style="margin-top:16px"><h2>Coverage of every sub-objective</h2>
      <p class="small">${s.coverage.length - gaps.length} of ${s.coverage.length} sub-objectives have a lesson and at least two questions.${gaps.length ? ` Gaps: ${gaps.map((g) => esc(g.topic_id)).join(", ")}.` : ""}</p>
      <div class="table-wrap"><table><thead><tr><th>Sub-objective</th><th>Lessons</th><th>Questions</th><th>Supplied guide</th><th>Status</th></tr></thead><tbody>
      ${s.coverage.map((c) => `<tr><td><strong>${esc(c.topic_id)}</strong> ${esc(c.topic_name)}</td><td>${c.lessons.map((l) => `<a href="#/lesson/${esc(l)}">${esc(l)}</a>`).join(", ") || "-"}</td><td>${c.question_count}</td><td>${esc(c.guide_coverage)}${c.guide_pages.length ? ` p. ${c.guide_pages.join(", ")}` : ""}</td><td><span class="chip ${c.status === "covered" ? "good" : "bad"}">${esc(c.status)}</span></td></tr>`).join("")}</tbody></table></div></div>
    <div class="card" style="margin-top:16px"><h2>Supplied study guide</h2>
      ${s.guide_source ? `<p class="small">${esc(s.guide_source.title)} by ${esc(s.guide_source.author)}, ${s.guide_source.page_count} pages. ${esc(s.guide_source.note)} <a href="${esc(s.guide_source.url)}" target="_blank" rel="noopener noreferrer">Original PDF</a></p>` : ""}
      <h3>Corrections to the guide</h3><ul class="small">${s.guide_accuracy_notes.map((n) => `<li><strong>p. ${n.pages.join(", ")}:</strong> ${esc(n.issue)} <br><span class="muted">Correction:</span> ${esc(n.correction)} <span class="muted">(${esc(n.source)})</span></li>`).join("")}</ul>
      <h3>Guide sections mapped to objectives</h3><table><thead><tr><th>Section</th><th>Pages</th><th>Coverage</th><th>Notes</th></tr></thead><tbody>${s.guide_sections.map((g) => `<tr><td>${esc(g.title)}</td><td>${g.pages.join(", ")}</td><td>${esc(g.coverage)}</td><td class="small">${esc(g.note)}</td></tr>`).join("")}</tbody></table></div>
    <div class="card" style="margin-top:16px"><h2>Supplementary sources</h2><ul class="small">${s.supplementary.map((x) => `<li><a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">${esc(x.title)}</a> <span class="muted">(${x.lessons.map(esc).join(", ")})</span></li>`).join("")}</ul></div>
    ${s.validation.errors.length ? `<div class="card" style="margin-top:16px"><h2>Content validation errors</h2><ul class="small">${s.validation.errors.map((e) => `<li>${esc(e)}</li>`).join("")}</ul></div>` : ""}`;
}

// ------------------------------------------------------------------ settings
async function viewSettings() {
  setNav("settings");
  const [s, backups] = await Promise.all([api("/api/settings"), api("/api/backups")]);
  const st = s.settings;
  view.innerHTML = `<h1>Settings</h1>
    <form id="sform" class="card" style="max-width:560px">
      <h2>Exam and study time</h2>
      <div class="field"><label for="exam">Exam date</label><input id="exam" type="date" value="${esc(st.exam_date || "")}" required></div>
      <div class="field"><label for="start">Course start date</label><input id="start" type="date" value="${esc(st.start_date || s.today)}" required></div>
      <div class="field"><label for="mins">Study minutes per day</label><input id="mins" type="number" min="20" max="600" step="5" value="${esc(st.minutes_per_day || 120)}"></div>
      <div class="field"><label for="rest">Lighter day</label><select id="rest"><option value="none">None</option>${WEEKDAYS.map((d, i) => `<option value="${i}" ${st.rest_weekday === i ? "selected" : ""}>${d}</option>`).join("")}</select></div>
      <p class="small muted">Saving rebuilds the plan from today. Completed lessons and all progress are kept.</p>
      <button class="primary">Save and rebalance</button><div id="serr"></div></form>
    <div class="card" style="margin-top:16px"><h2>Backups</h2>
      <p class="small">Progress is stored locally in <code>progress/progress.db</code>. A backup is taken automatically each time the app starts, before any import and before any restore. The newest 20 of each kind are kept.</p>
      <div class="row"><button id="mkbackup">Back up now</button><a class="btn" href="/api/export">Export progress (JSON)</a></div>
      <table style="margin-top:10px"><tbody>${backups.map((b) => `<tr><td><code>${esc(b.name)}</code></td><td class="muted small">${Math.round(b.size / 1024)} KB</td><td><button data-restore="${esc(b.name)}">Restore</button></td></tr>`).join("") || "<tr><td class='muted'>No backups yet.</td></tr>"}</tbody></table></div>
    <div class="card" style="margin-top:16px"><h2>Import progress</h2>
      <p class="small">Replaces all current progress with an exported file. Your current progress is backed up first.</p>
      <input id="imp" type="file" accept="application/json,.json"><button id="doimp" class="danger" style="margin-left:8px">Import</button></div>`;
  document.getElementById("sform").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await post("/api/settings", { exam_date: document.getElementById("exam").value, start_date: document.getElementById("start").value, minutes_per_day: Number(document.getElementById("mins").value), rest_weekday: document.getElementById("rest").value });
      toast("Saved. Your plan has been rebalanced.");
    } catch (err) { document.getElementById("serr").innerHTML = errorBox(err); }
  });
  document.getElementById("mkbackup").addEventListener("click", async () => { try { const r = await post("/api/backups"); toast(`Backup created: ${r.created}`); viewSettings(); } catch (e) { toast(e.message); } });
  on("[data-restore]", "click", async (e) => {
    const name = e.currentTarget.dataset.restore;
    if (!confirm(`Restore ${name}? Current progress will be replaced (a safety backup is taken first).`)) return;
    try { await post("/api/backups/restore", { name, confirm: true }); toast("Restored."); viewSettings(); } catch (err) { toast(err.message); }
  });
  document.getElementById("doimp").addEventListener("click", async () => {
    const f = document.getElementById("imp").files[0];
    if (!f) return toast("Choose an exported JSON file first.");
    let data;
    try { data = JSON.parse(await f.text()); } catch { return toast("That file is not valid JSON."); }
    if (!confirm("Replace all current progress with this file? A backup is taken first.")) return;
    try { await post("/api/import", { data, confirm: true }); toast("Progress imported."); go("#/dashboard"); } catch (e) { toast(e.message); }
  });
}

// ------------------------------------------------------------------ router
async function route() {
  stopTimer();
  const parts = (location.hash || "#/dashboard").slice(2).split("/");
  const [name, a, b] = parts;
  try {
    switch (name) {
      case "setup": return await viewSetup();
      case "plan": return await viewPlan(a);
      case "curriculum": return await viewCurriculum();
      case "lesson": return await viewLesson(a, b);
      case "session": return await viewSession(a);
      case "results": return await viewResults(a);
      case "practice": return await viewPractice();
      case "weak": return await viewWeak();
      case "examday": return await viewExamDay();
      case "acronyms": return await viewAcronyms();
      case "acronymquiz": return await viewAcronymQuiz();
      case "challenge": return await viewChallenge();
      case "unseen": return await viewUnseen();
      case "revision": return await viewRevision();
      case "mocks": return await viewMocks();
      case "analytics": return await viewAnalytics();
      case "glossary": return await viewGlossary();
      case "sources": return await viewSources();
      case "settings": return await viewSettings();
      default: return await viewDashboard();
    }
  } catch (e) {
    view.innerHTML = `<h1>Something went wrong</h1>${errorBox(e)}<p><a href="#/dashboard">Back to the dashboard</a></p>`;
  }
}
document.querySelector(".nav-toggle").addEventListener("click", (e) => {
  const links = document.getElementById("nav-links");
  const open = links.classList.toggle("open");
  e.currentTarget.setAttribute("aria-expanded", String(open));
});
document.querySelectorAll(".nav-links a").forEach((a) => a.addEventListener("click", () => document.getElementById("nav-links").classList.remove("open")));
window.addEventListener("hashchange", route);
loadNotices();
route();

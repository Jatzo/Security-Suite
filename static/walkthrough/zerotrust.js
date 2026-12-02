// Zero Trust walkthrough. Plain script, no dependencies.
// Static slides use data-step reveals. The animated slides (planes, context, request, answers, scope) are
// drawn by pure functions of the step: the same step always gives the same page.
(function () {
  var $ = function (id) { return document.getElementById(id); };
  var esc = Deck.esc;

  function setHtml(id, html) { var el = $(id); if (el) el.innerHTML = html; }
  function toggle(id, cls, on) { var el = $(id); if (el) el.classList.toggle(cls, !!on); }
  function chip(kind, text) { return '<span class="chip ' + kind + '">' + text + "</span>"; }

  var STEPS = { title: 2, perimeter: 3, planes: 6, ideas: 3, context: 5, request: 6, answers: 3, scope: 3, clues: 8, traps: 5, check: 6 };

  // ---- slide: planes (the page is written in the html; the step only lights parts of it)
  var PLANE_IDS = ["zt-control", "zt-engine", "zt-admin", "zt-bridge", "zt-data", "zt-pep", "zt-zone"];
  var PLANE_ON = [[], ["zt-control"], ["zt-engine"], ["zt-admin", "zt-bridge"], ["zt-data"], ["zt-pep"], ["zt-zone"]];
  var PLANE_NOTES = [
    "Zero Trust splits the work into two planes. One thinks. The other carries traffic.",
    "The control plane makes the decisions and sets up access. User traffic does not flow through it.",
    "The policy engine decides whether to grant, deny or revoke access. It weighs policy and context.",
    "The policy administrator carries out that decision. It tells the enforcement point to open or close the session. It does not decide.",
    "The data plane carries the real traffic, from the subject and their system to the resource.",
    "The policy enforcement point sits on that path. It lets the session through or cuts it. It enforces. It does not decide.",
    "The implicit trust zone is the area behind the enforcement point where traffic is trusted. Zero Trust keeps it as small as possible."
  ];

  // ---- slide: context
  var CTX_NOTES = [
    "Before it decides, the policy engine collects context. These are four examples.",
    "Device health. Is the machine patched, encrypted and managed? An unhealthy device is a risk even with the right password.",
    "Sign-in risk. Was MFA passed? Does this look like Dana, or like someone using her password?",
    "Location. Is the request from a place and a time that make sense for this person?",
    "Threat intelligence. Is the source address or the account named in current threat feeds?",
    "The engine weighs every input against policy and answers: grant, deny or revoke. More context gives a better decision."
  ];

  // ---- slide: request (sequence diagram, four actors, one message per step)
  // from and to are actor numbers 0 to 3. A message with self set is a step the actor takes alone.
  var REQ_ACTORS = [
    { name: "Contractor", sub: "Dana and her laptop", plane: "data plane" },
    { name: "Gateway", sub: "policy enforcement point", plane: "data plane" },
    { name: "Control plane", sub: "policy engine and policy administrator", plane: "control plane" },
    { name: "Loan application", sub: "the resource", plane: "data plane" }
  ];
  var REQ_MSGS = [
    { from: 0, to: 1, text: "Asks for the loan application" },
    { from: 1, to: 2, text: "May this go through?" },
    { self: 2, text: "Engine weighs the context: grant" },
    { from: 2, to: 1, text: "Administrator: open a session" },
    { from: 1, to: 3, text: "Session to this one application" },
    { self: 2, text: "Keeps watching, can revoke" }
  ];
  var REQ_NOTES = [
    "Dana is a contractor at a partner firm. She needs the loan application and nothing else. Follow one request.",
    "Dana's request reaches the gateway. The gateway is the enforcement point. It cannot decide, so it holds the request.",
    "The gateway asks the control plane. Nothing reaches the application yet.",
    "The policy engine weighs the policy and the context: identity, device health, sign-in risk, location, threat intelligence. Here the answer is grant.",
    "The policy administrator tells the gateway to set up the session for this request.",
    "The gateway now passes Dana's traffic to the loan application, and only that application. The other systems stay closed to this session.",
    "Trust is for this session only. If the context changes, the engine can change its answer and the session can be cut."
  ];

  // ---- slide: answers
  var PASS = "Pass";
  var SCENES = [
    { title: "A normal day", rows: [[PASS, "Patched and encrypted"], [PASS, "MFA passed, normal pattern"], [PASS, "Expected country and hours"], [PASS, "Not on any bad list"]],
      kind: "good", word: "Grant", text: "The engine grants. The administrator tells the gateway to open a session to the loan application only." },
    { title: "Scenario A: an unhealthy device", rows: [["Fail", "Patches missing, security agent off"], [PASS, "MFA passed, normal pattern"], [PASS, "Expected country and hours"], [PASS, "Not on any bad list"]],
      kind: "bad", word: "Deny", text: "The right password is not enough. The engine denies, the administrator tells the gateway to refuse, and no session opens." },
    { title: "Scenario B: a risky sign-in", rows: [[PASS, "Patched and encrypted"], ["Raised", "Unusual pattern, such as an odd hour"], [PASS, "Expected country and hours"], [PASS, "Not on any bad list"]],
      kind: "wait", word: "Step up", text: "The engine does not grant yet. Policy asks for a stronger proof first, such as another authentication factor." },
    { title: "Scenario B, after the extra factor", rows: [[PASS, "Patched and encrypted"], [PASS, "Extra factor completed, risk back to normal"], [PASS, "Expected country and hours"], [PASS, "Not on any bad list"]],
      kind: "good", word: "Grant", text: "The engine now grants. The session opens to the loan application only." }
  ];
  var SOURCES = ["Device health", "Sign-in risk", "Location", "Threat intelligence"];

  // ---- slide: scope
  var SCOPE_NOTES = [
    "Dana's job needs one thing: the loan application.",
    "An attacker steals Dana's password and signs in as her.",
    "Perimeter trust: the attacker is inside, and inside is trusted. All four systems are reachable.",
    "Zero Trust: each system has its own gate, and Dana's policy allows only the loan application. The attacker reaches one system, not four. Checks on the device and location may stop even that."
  ];

  // ---- sequence diagram
  function seq(actors, msgs, step, animate) {
    var cur = step >= 1 && step <= msgs.length ? step - 1 : -1;
    var lit = [];
    if (cur >= 0) lit = msgs[cur].self !== undefined ? [msgs[cur].self] : [msgs[cur].from, msgs[cur].to];
    var h = '<div class="zt-actors">';
    actors.forEach(function (a, i) {
      h += '<div class="zt-actor zt-a' + i + (lit.indexOf(i) >= 0 ? " on" : "") + '"><em>' + esc(a.plane) + "</em><strong>" + esc(a.name) + "</strong><span>" + esc(a.sub) + "</span></div>";
    });
    h += '</div><div class="zt-rows">';
    msgs.forEach(function (m, i) {
      var state = i === cur ? "cur" : (i < step ? "past" : "fut");
      var cls = "zt-mrow " + state + (state === "cur" && animate ? " fresh" : "");
      if (m.self !== undefined) {
        h += '<div class="' + cls + '"><div class="zt-selfbox zt-self' + m.self + '"><span class="sr-only">' + esc(actors[m.self].name) + ": </span><b>" + (i + 1) + ".</b> " + esc(m.text) + "</div></div>";
      } else {
        var lo = Math.min(m.from, m.to), hi = Math.max(m.from, m.to);
        h += '<div class="' + cls + '"><div class="zt-arr ' + (m.to > m.from ? "zt-r" : "zt-l") + " zt-s" + lo + hi + '">' +
          '<span class="zt-label"><span class="sr-only">' + esc(actors[m.from].name) + " to " + esc(actors[m.to].name) + ": </span><b>" + (i + 1) + ".</b> " + esc(m.text) + "</span>" +
          '<span class="zt-ln"></span></div></div>';
      }
    });
    return h + "</div>";
  }

  var draw = {
    planes: function (s) {
      var on = PLANE_ON[s] || [];
      PLANE_IDS.forEach(function (id) { toggle(id, "on", on.indexOf(id) >= 0); });
      setHtml("zt-planes-note", PLANE_NOTES[s] || "");
    },
    context: function (s) {
      for (var i = 1; i <= 4; i++) toggle("zt-src" + i, "on", s === i);
      toggle("zt-ctx-engine", "on", s >= 5);
      var e;
      if (s === 0) e = "<strong>Policy engine</strong>: waiting for context";
      else if (s < 5) e = "<strong>Policy engine</strong>: weighing the context, " + s + " of 4 inputs read";
      else e = "<strong>Policy engine</strong>: " + chip("good", "Grant") + " all four inputs agree with policy";
      setHtml("zt-ctx-engine", e);
      setHtml("zt-context-note", CTX_NOTES[s] || "");
    },
    request: function (s, animate) {
      setHtml("zt-request-diagram", seq(REQ_ACTORS, REQ_MSGS, s, animate));
      setHtml("zt-request-note", REQ_NOTES[s] || "");
    },
    answers: function (s) {
      var sc = SCENES[s];
      if (!sc) return;
      var t = '<table class="zt-ctxtable"><thead><tr><th>Context</th><th>Result</th><th>Detail</th></tr></thead><tbody>';
      sc.rows.forEach(function (r, i) {
        var kind = r[0] === PASS ? "good" : (r[0] === "Fail" ? "bad" : "wait");
        t += "<tr><td>" + esc(SOURCES[i]) + "</td><td>" + chip(kind, esc(r[0])) + "</td><td>" + esc(r[1]) + "</td></tr>";
      });
      setHtml("zt-answers-table", t + "</tbody></table>");
      setHtml("zt-answers-card", "<h3>" + esc(sc.title) + "</h3><p>The policy engine decides: " + chip(sc.kind, esc(sc.word)) + "</p><p>" + esc(sc.text) + "</p>");
    },
    scope: function (s) {
      for (var i = 1; i <= 4; i++) {
        var p = $("zt-p" + i), z = $("zt-z" + i);
        if (p) {
          p.classList.toggle("reach", s >= 2);
          p.querySelector(".zt-badge").textContent = s >= 2 ? "Reachable" : "";
        }
        if (z) {
          z.classList.toggle("reach", s >= 3 && i === 1);
          z.classList.toggle("block", s >= 3 && i !== 1);
          z.querySelector(".zt-badge").textContent = s >= 3 ? (i === 1 ? "Reachable" : "Blocked") : "";
        }
      }
      setHtml("zt-scope-note", SCOPE_NOTES[s] || "");
    }
  };

  function slow() { return 5200; }
  Deck.start({
    steps: STEPS,
    draw: draw,
    waits: { planes: slow, context: slow, request: slow, answers: function () { return 6200; }, scope: function () { return 5600; } }
  });
})();

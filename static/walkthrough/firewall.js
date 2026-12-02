// Worked example of a firewall performance-based question. Plain script, no dependencies.
// Each slide has numbered steps. Elements marked data-step appear as the step reaches them;
// the tables are drawn by the functions below, and the scan runs the first-match rule on real data.
(function () {
  var $ = function (id) { return document.getElementById(id); };
  var esc = Deck.esc;
  var later = null; // set by the engine on every draw

  // ---- the ruleset: [source, destination, protocol, port, action]
  var DENY = ["Guest Wi-Fi", "Catalogue server", "Any", "Any", "Deny"];
  var STAFF = ["Staff PCs", "Catalogue server", "TCP", "443", "Allow"];
  var ADMIN = ["Admin PC", "Catalogue server", "TCP", "22", "Allow"];
  var G443 = ["Guest Wi-Fi", "Any", "TCP", "443", "Allow"];
  var G80 = ["Guest Wi-Fi", "Any", "TCP", "80", "Allow"];
  var FINAL = [DENY, STAFF, ADMIN, G443, G80];
  var BUILT = [STAFF, ADMIN, G443, G80, DENY]; // the order they were written in
  var IMPLICIT = ["Any", "Any", "Any", "Any", "Deny"];

  var TESTS = [
    { name: "A staff PC opens the catalogue", src: "Staff PCs", srcIp: "10.20.1.15", dst: "Catalogue server", dstIp: "10.20.10.5", proto: "TCP", port: "443", expect: "Allow" },
    { name: "A guest phone opens a public website", src: "Guest Wi-Fi", srcIp: "10.20.50.33", dst: "Internet", dstIp: "203.0.113.10", proto: "TCP", port: "443", expect: "Allow" },
    { name: "A guest phone tries the catalogue", src: "Guest Wi-Fi", srcIp: "10.20.50.33", dst: "Catalogue server", dstIp: "10.20.10.5", proto: "TCP", port: "443", expect: "Deny" },
    { name: "The admin PC connects over SSH", src: "Admin PC", srcIp: "10.20.99.7", dst: "Catalogue server", dstIp: "10.20.10.5", proto: "TCP", port: "22", expect: "Allow" },
    { name: "A staff PC tries SSH to the catalogue", src: "Staff PCs", srcIp: "10.20.1.15", dst: "Catalogue server", dstIp: "10.20.10.5", proto: "TCP", port: "22", expect: "Deny" },
    { name: "A guest phone opens a site over HTTP", src: "Guest Wi-Fi", srcIp: "10.20.50.33", dst: "Internet", dstIp: "203.0.113.10", proto: "TCP", port: "80", expect: "Allow" }
  ];

  var STEPS = { title: 2, task: 4, anatomy: 3, method: 4, build: 4, order: 2, final: 3, tests: 6, slips: 6, check: 6 };

  // first match wins; -1 means the implicit deny
  function match(rules, t) {
    for (var i = 0; i < rules.length; i++) {
      var r = rules[i];
      if ((r[0] === "Any" || r[0] === t.src) && (r[1] === "Any" || r[1] === t.dst) &&
          (r[2] === "Any" || r[2] === t.proto) && (r[3] === "Any" || r[3] === t.port)) return i;
    }
    return -1;
  }


  // rows: [{cells, cls}] ; withImplicit adds the greyed last row
  function tableHtml(rows, withImplicit) {
    var head = "<thead><tr><th>#</th><th>Source</th><th>Destination</th><th>Protocol</th><th>Port</th><th>Action</th></tr></thead>";
    var body = rows.map(function (r, i) {
      var c = r.cells;
      return '<tr class="' + (r.cls || "") + '"><td class="num">' + (i + 1) + "</td><td>" + esc(c[0]) + "</td><td>" + esc(c[1]) + "</td><td>" + esc(c[2]) +
        "</td><td>" + esc(c[3]) + '</td><td class="act-' + c[4].toLowerCase() + '">' + esc(c[4]) + "</td></tr>";
    }).join("");
    if (withImplicit) {
      body += '<tr class="implicit"><td class="num">end</td><td colspan="4">Anything else (implicit deny, not written by you)</td><td class="act-deny">Deny</td></tr>';
    }
    return "<table>" + head + "<tbody>" + body + "</tbody></table>";
  }
  function plain(rules, cls) { return rules.map(function (r, i) { return { cells: r, cls: cls && cls[i] ? cls[i] : "" }; }); }


  // Run the first-match scan down a table. Calls done(matchIndex) when it has landed.
  function scan(el, rules, t, withImplicit, animate, tok, done) {
    var m = match(rules, t);
    var last = m === -1 ? rules.length : m; // index of the row that decides (rules.length is the implicit row)
    var verdict = m === -1 ? "Deny" : rules[m][4];
    function paint(upTo, final) {
      var cls = [];
      for (var i = 0; i < rules.length; i++) cls.push(i <= upTo && i < last ? "scan" : "");
      if (final && m !== -1) cls[m] = verdict === "Allow" ? "hit-allow" : "hit-deny";
      el.innerHTML = tableHtml(plain(rules, cls), withImplicit);
      if (final && m === -1 && withImplicit) el.querySelector("tr.implicit").className = "implicit hit-deny";
    }
    if (!animate) { paint(last, true); done(m); return; }
    var i = 0;
    (function tick() {
      if (i < last) { paint(i, false); i++; later(tok, 380, tick); }
      else { paint(last, true); done(m); }
    })();
  }

  // ---- per-slide drawing; each is a pure function of the step (animate is true only when moving forward)
  var draw = {
    anatomy: function (s, animate, tok, t) { later = t.later;
      $("anatomy").innerHTML = tableHtml([{ cells: ["Staff PCs", "Catalogue server", "TCP", "443", "Allow"] }], false);
    },
    build: function (s, animate, tok, t) { later = t.later;
      var needs = ["n1", "n2", "n3"];
      needs.forEach(function (id) { $(id).className = ""; });
      var rows = [];
      var notes = ["Start with an empty list and take the needs one at a time.",
        "Need 1: staff to the catalogue, TCP 443, Allow.",
        "Need 2: the admin PC to the catalogue, TCP 22, Allow.",
        "Need 3: guests browse the web, so two rules, ports 443 and 80, to Any destination.",
        "The &ldquo;never&rdquo; becomes its own Deny rule. I added it last, so it landed at the bottom. Is that a problem?"];
      if (s >= 1) rows.push({ cells: STAFF });
      if (s >= 2) rows.push({ cells: ADMIN });
      if (s >= 3) { rows.push({ cells: G443 }); rows.push({ cells: G80 }); }
      if (s >= 4) rows.push({ cells: DENY, cls: "warn" });
      var focus = s >= 1 && s <= 3 ? needs[s - 1] : (s === 4 ? "n3" : null);
      if (focus) $(focus).className = "on";
      if (animate && rows.length) rows[rows.length - 1].cls = (rows[rows.length - 1].cls + " fresh").trim();
      $("buildTable").innerHTML = tableHtml(rows, s >= 4);
      $("buildNote").innerHTML = notes[s];
    },
    order: function (s, animate, tok, t) { later = t.later;
      var guest = TESTS[2];
      var wrongOrder = s < 2;
      var rules = wrongOrder ? BUILT : FINAL;
      $("orderTest").innerHTML = "";
      var msg = ["Same rules, written in the order I thought of them. Now a guest phone asks for the catalogue over HTTPS (TCP 443). That must be blocked.",
        "The packet runs down the list. Rule 3 matches first, so the firewall allows it and never reads the Deny below. The exception is swallowed.",
        "Move the Deny to the top. Now the same packet meets it first and is blocked. Specific above general."];
      $("orderNote").innerHTML = msg[s];
      if (s === 0) { $("orderTable").innerHTML = tableHtml(plain(rules), true); return; }
      scan($("orderTable"), rules, guest, true, animate, tok, function (m) {
        var allowed = m !== -1 && rules[m][4] === "Allow";
        $("orderTest").innerHTML = "Guest phone to catalogue, TCP 443: " + (allowed
          ? '<span class="chip bad">Allowed by rule ' + (m + 1) + " (wrong)</span>"
          : '<span class="chip good">Denied by rule ' + (m + 1) + " (right)</span>");
      });
    },
    final: function (s, animate, tok, t) { later = t.later;
      var cls = ["", "", "", "", ""];
      if (s === 1) cls[0] = "hit-deny";
      if (s === 2) { cls[3] = "scan"; cls[4] = "scan"; cls[1] = "scan"; cls[2] = "scan"; }
      var html = tableHtml(plain(FINAL, cls), true);
      $("finalTable").innerHTML = html;
      if (s === 3) $("finalTable").querySelector("tr.implicit").className = "implicit hit-deny";
    },
    tests: function (s, animate, tok, t2) { later = t2.later;
      var card = $("testCard");
      if (s === 0) {
        $("testTable").innerHTML = tableHtml(plain(FINAL), true);
        card.innerHTML = "<h3>Six traffic cases</h3><p>Each one runs down the list from the top. The first rule that matches decides.</p><p class=\"muted\">Press Next to run the first.</p>";
        return;
      }
      var t = TESTS[s - 1];
      card.innerHTML = "<h3>Case " + s + " of " + TESTS.length + ": " + esc(t.name) + "</h3><dl><dt>From</dt><dd>" + esc(t.src) + " (" + esc(t.srcIp) +
        ")</dd><dt>To</dt><dd>" + esc(t.dst) + " (" + esc(t.dstIp) + ")</dd><dt>Traffic</dt><dd>" + esc(t.proto) + " " + esc(t.port) +
        "</dd><dt>Should be</dt><dd>" + (t.expect === "Allow" ? "Allowed" : "Blocked") + '</dd></dl><p id="verdict"><span class="chip wait">Checking rule by rule</span></p>';
      scan($("testTable"), FINAL, t, true, animate, tok, function (m) {
        var action = m === -1 ? "Deny" : FINAL[m][4];
        var where = m === -1 ? "the implicit deny" : "rule " + (m + 1);
        var ok = action === t.expect;
        var v = $("verdict");
        if (v) v.innerHTML = '<span class="chip ' + (ok ? "good" : "bad") + '">' + (action === "Allow" ? "Allowed" : "Denied") + " by " + where + "</span> " + (ok ? "As it should be." : "Not what was wanted.");
      });
    }
  };

  Deck.start({
    steps: STEPS,
    draw: draw,
    waits: { tests: function (s) { return s > 0 ? 6200 : 4200; }, order: function (s) { return s > 0 ? 6200 : 4200; } }
  });
})();

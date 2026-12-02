// Walkthrough of risk management: the order of the stages, the words, the sums, the strategies, the BIA,
// an ordering question and the incident response order. Plain script, no dependencies.
// Static slides use data-step in the page. The slides below are drawn by a pure function of the step.
(function () {
  var $ = function (id) { return document.getElementById(id); };

  // set the contents of an element, if it is on the page
  function put(id, html) { var el = $(id); if (el) el.innerHTML = html; }
  function money(n) { return "\u00a3" + String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ","); }
  function num(n) { return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ","); }
  function fresh(animate, yes) { return animate && yes ? " risk-fresh" : ""; }
  function grow(animate, yes) { return animate && yes ? " risk-grow" : ""; }

  var STEPS = { title: 2, order: 8, appetite: 5, register: 4, maths: 8, strategy: 5, bia: 4, ordering: 7, incident: 7, slips: 7, check: 6 };

  // ---- 1. the seven stages
  var STAGES = [
    { name: "Identify and record", clue: "workshop, scan, register entry, owner",
      note: "Find the risk and write it in the risk register. Give it an owner straight away." },
    { name: "Assess", clue: "likelihood, impact, SLE, ALE, heat map",
      note: "Size it. Qualitative means high, medium, low. Quantitative means money: SLE and ALE." },
    { name: "Compare and prioritise", clue: "appetite, tolerance, threshold, ranked",
      note: "Hold the result against the board's appetite and tolerance. Rank what needs action first." },
    { name: "Choose a strategy", clue: "the owner decides: avoid, mitigate, transfer, accept",
      note: "The risk owner picks one. Accepting is still a decision, and it is recorded." },
    { name: "Implement controls", clue: "install, configure, policy, train, go live",
      note: "Put the chosen treatment in place. Nothing is measured until this is done." },
    { name: "Reassess and measure residual risk", clue: "residual risk, what is left, test the control",
      note: "Check the controls work, then measure the risk that is left. Compare it with tolerance again." },
    { name: "Report, document, monitor and review", clue: "management report, KRI, review date, ongoing",
      note: "Tell management, update the register, watch the indicators and set the next review." }
  ];

  // ---- 2. appetite, tolerance, threshold
  // positions are percentages along the scale from low risk to high risk
  var APP = 40, TOL = 60;
  var SCALE_TEXT = [
    "<p>Risk is not all or nothing. Every organisation decides how much it can live with.</p><p>Three terms mark that out on one scale. Press Next to draw them.</p>",
    "<h3>Risk appetite</h3><p>How much risk the organisation is willing to take to reach its goals.</p><p>Set by the board and senior management. Broad and strategic.</p><p class=\"risk-clue\">Clues: the board, strategy, willing to take.</p>",
    "<h3>Risk tolerance</h3><p>How far from the appetite the organisation will accept in practice. The acceptable deviation.</p><p class=\"risk-clue\">Clues: acceptable, deviation, range, limit.</p>",
    "<h3>Risk threshold</h3><p>The point at which action is required. Cross it and the risk must be treated or escalated.</p><p class=\"risk-clue\">Clues: act, trigger, escalate. Sources draw the line a little differently. In a question, threshold means &ldquo;time to act&rdquo;.</p><p><strong>Appetite is the target. Tolerance is the allowed wobble. Threshold is the line.</strong></p>",
    "<h3>Three risks on the scale</h3><p><strong>A</strong> is within appetite. Monitor it.</p><p><strong>B</strong> is inside the tolerance band. The owner may accept it, with sign-off and a review date.</p><p><strong>C</strong> is past the threshold. Treat it now.</p>",
    "<h3>Appetite has a style</h3><p><strong>Expansionary:</strong> willing to take more risk to grow.</p><p><strong>Conservative:</strong> prefers low risk, even if growth is slower.</p><p><strong>Neutral:</strong> balances the two.</p>"
  ];

  // ---- 3. inherent and residual
  var INH = 85, RES = 35, TOLBAR = 50;
  var METER_TEXT = [
    "<h3>Inherent risk</h3><p>The risk before any controls are applied.</p><p class=\"risk-clue\">Clues: before controls, untreated, raw.</p>",
    "<h3>Residual risk</h3><p>The risk that remains after the controls are in place.</p><p class=\"risk-clue\">Clues: after controls, what is left, remaining.</p>",
    "<h3>Compare it with tolerance</h3><p>Under the line: the owner can accept what is left. Over the line: more treatment.</p><p>Residual risk never reaches zero. It still needs an owner and a review.</p>",
    "<h3>The risk register</h3><p>One row for each risk. It is the living record: the owner, the likelihood and impact, the chosen strategy and the status, kept up to date.</p>",
    "<h3>The risk register</h3><p>One row for each risk. It is the living record: the owner, the likelihood and impact, the chosen strategy and the status, kept up to date.</p>"
  ];

  // ---- 4. the sums (every figure is worked out here, not typed)
  var AV = 400000, EF = 0.2, ARO = 0.25;
  var SLE = AV * EF;            // 80,000
  var ALE = SLE * ARO;          // 20,000
  var ALE_AFTER = 5000, CONTROL = 6000;
  var CUT = ALE - ALE_AFTER;    // 15,000
  var NET = CUT - CONTROL;      // 9,000
  var WITH_CONTROL = ALE_AFTER + CONTROL; // 11,000

  function crow(tag, what, sum, now, animate, compact) {
    return '<div class="risk-crow' + (now ? " now" : "") + (compact ? " compact" : "") + fresh(animate, now) + '"><span class="risk-tag">' + tag + '</span><div><div class="risk-what">' + what + '</div><div class="risk-sum">' + sum + "</div></div></div>";
  }

  // ---- 5. strategies
  var STRATS = [
    { name: "Avoid", does: "Stop the activity that creates the risk.", clue: "stop, withdraw, retire, do not proceed",
      ex: "Switch the booking page off and take bookings by phone.", verdict: "Loses the service", vcls: "wait",
      note: "Avoiding removes the risk by ending the activity. It also ends the online booking the clinic needs." },
    { name: "Mitigate", does: "Reduce the likelihood or the impact with controls.", clue: "reduce, patch, harden, segment, train, back up",
      ex: "Patch the plug-in and put a web application firewall (WAF) in front of it.", verdict: "Under tolerance, net +" + money(NET), vcls: "good",
      note: "A patch and a firewall cost " + money(CONTROL) + " a year and cut the expected loss to " + money(ALE_AFTER) + ". That is under the " + money(10000) + " tolerance, with a net saving of " + money(NET) + " a year." },
    { name: "Transfer", does: "Move the cost to a third party. The risk stays.", clue: "insurance, contract, outsource, third party",
      ex: "Buy cyber insurance, or make the hosting supplier liable by contract.", verdict: "Cost moves, flaw stays", vcls: "wait",
      note: "Insurance may pay for a loss. It does not close the flaw, and the clinic still answers for its patients' data. Transfer moves the cost, not the risk." },
    { name: "Accept", does: "Live with the risk by a recorded decision.", clue: "exception, exemption, sign-off, review date, within tolerance",
      ex: "The owner signs off the flaw as an exception, with a review date.", verdict: "Over tolerance", vcls: "bad",
      note: "Acceptance is a documented decision, often an exception or exemption with a review date. Here the loss of " + money(ALE) + " is over the " + money(10000) + " tolerance, so accepting it alone is not allowed." }
  ];
  var STRAT_NOTES = [
    "Four cards. Each has a clue word. Press Next to test each one against the scenario.",
    STRATS[0].note, STRATS[1].note, STRATS[2].note, STRATS[3].note,
    "Pick: <strong>mitigate</strong>. It keeps the service and brings the loss under tolerance. Avoid loses the service. Transfer leaves the flaw. Accept breaks tolerance. Record the choice and the owner in the register."
  ];

  // ---- 6. BIA
  var BIA_TEXT = [
    "<h3>Business impact analysis (BIA)</h3><p>Finds the critical functions, what an outage costs, and what each one depends on. It sets the recovery targets.</p>",
    "<h3>RPO: recovery point objective</h3><p>The most data, measured back in time, the business can afford to lose. It is a point in time: the last good copy.</p><p>It sets how often you back up. An RPO of 2 hours means a backup at least every 2 hours.</p><p class=\"risk-clue\">Clues: data loss, last good backup, point in time.</p>",
    "<h3>RTO: recovery time objective</h3><p>The longest the service may be down before the damage is too great. It is a length of time.</p><p>It sets what recovery you need: failover, a hot, warm or cold site, or restore from backup.</p><p class=\"risk-clue\">Clues: back online, downtime, how long.</p>",
    "<h3>MTBF and MTTR</h3><p><strong>MTBF</strong>, mean time between failures: how long it usually runs before it breaks. A measure of reliability.</p><p><strong>MTTR</strong>, mean time to repair (or restore): how long a fix usually takes.</p><p class=\"risk-clue\">Clues: between failures, repair.</p>",
    "<h3>What the BIA is used for</h3><p>Ranking which systems are restored first. Setting the RTO and RPO. Choosing backups and recovery sites. Justifying the spend. Feeding the continuity and disaster recovery plans.</p><p>The register asks what could go wrong. The BIA asks what an outage would cost.</p>"
  ];

  // ---- 7. the ordering question: in stage order; the letter is what the question would show
  var ITEMS = [
    { letter: "D", html: "A <mark>workshop</mark> lists the risks and each gets an <mark>owner</mark> in the <mark>register</mark>.", short: "workshop, owner, register" },
    { letter: "B", html: "The team <mark>works out the ALE</mark> of each risk.", short: "works out the ALE" },
    { letter: "F", html: "The results are <mark>compared with the board's appetite</mark>.", short: "compared with appetite" },
    { letter: "A", html: "The risk <mark>owner decides</mark> to mitigate.", short: "owner decides" },
    { letter: "G", html: "The new controls <mark>go live</mark>.", short: "controls go live" },
    { letter: "C", html: "<mark>Residual risk</mark> is measured after go-live.", short: "residual risk measured" },
    { letter: "E", html: "A <mark>report</mark> goes to management and a review date is set.", short: "report, review date" }
  ];
  // stage numbers placed by each step, in the order they are placed
  var PLACED = [[], [1], [1, 7], [1, 7, 2], [1, 7, 2, 3], [1, 7, 2, 3, 4], [1, 7, 2, 3, 4, 5, 6], [1, 7, 2, 3, 4, 5, 6]];
  var NEWEST = [[], [1], [7], [2], [3], [4], [5, 6], []];
  var ORD_NOTES = [
    "Seven cards in a jumbled order. The underlined words are the clues.",
    "First: the workshop and the register entry (D). Nothing can be sized until it is on the list.",
    "Last: the report and the review date (E). Reporting closes the pass, and the loop starts again.",
    "Middle: the calculation (B) comes before any comparison. You cannot compare a number you do not have.",
    "Next: the results meet the board's appetite (F). The number is held against the target.",
    "Then the owner decides (A). A strategy needs the comparison first.",
    "Controls go live (G) before anyone can measure what is left (C). Residual risk is measured after the controls.",
    "Read it back: D, B, F, A, G, C, E. Find, size, compare, choose, do, re-check, report."
  ];

  // ---- 8. incident response
  var IR = [
    { name: "Preparation", clue: "plan, playbook, training, tools, contacts", note: "Before anything happens: a plan, playbooks, trained staff, tools and contacts." },
    { name: "Detection", clue: "alert, monitoring, user report", note: "Something raises the alarm: an alert, a monitoring tool or a user's report." },
    { name: "Analysis", clue: "confirm, scope, severity, triage", note: "Confirm it is real, find the scope, judge the severity and decide who to call." },
    { name: "Containment", clue: "isolate, disconnect, block, disable", note: "Stop it spreading. Isolate the host, disable the account, block the address. Keep the evidence." },
    { name: "Eradication", clue: "remove malware, patch, rebuild", note: "Now remove the cause: delete the malware, close the hole, rebuild the host. Cleaning up before containing lets it spread or come back." },
    { name: "Recovery", clue: "restore from backup, return to service, monitor", note: "Return to normal: restore from clean backups, test, and watch closely." },
    { name: "Lessons learned", clue: "review, report, update the plan", note: "Review what happened and what worked, and update the plan. Then preparation starts again." }
  ];

  // ---- drawing: each is a pure function of the step
  var draw = {
    order: function (s, animate) {
      var rows = STAGES.map(function (st, i) {
        var n = i + 1;
        if (n > s) return '<li class="risk-row risk-ghost" style="--i:' + i + '"><span class="risk-num">' + n + "</span><span></span></li>";
        var now = n === s;
        return '<li class="risk-row' + (now ? " risk-now" : "") + fresh(animate, now) + '" style="--i:' + i + '"><span class="risk-num">' + n +
          '</span><span class="risk-body"><strong>' + st.name + '</strong><span class="risk-cl">Clues: ' + st.clue + "</span></span></li>";
      }).join("");
      if (s >= 8) rows += '<li class="risk-loop' + fresh(animate, true) + '">Back to stage 1. New risks appear, old ones change, and controls stop working.</li>';
      put("riskStair", rows);
      var notes = ["Seven stages, one loop. Press Next to build the staircase one stage at a time."];
      STAGES.forEach(function (st, i) { notes.push("<strong>" + (i + 1) + ". " + st.name + ".</strong> " + st.note); });
      notes.push("<strong>Find it, size it, compare it, choose, do it, check it, report it.</strong> Then round again.");
      put("riskOrderNote", notes[s]);
    },

    appetite: function (s, animate) {
      var h = '<div class="risk-track">';
      if (s >= 1) h += '<div class="risk-zone risk-z-ok' + grow(animate, s === 1) + '" style="left:0;width:' + APP + '%">Within appetite</div>';
      if (s >= 2) h += '<div class="risk-zone risk-z-tol' + grow(animate, s === 2) + '" style="left:' + APP + '%;width:' + (TOL - APP) + '%">Tolerance</div>';
      if (s >= 3) h += '<div class="risk-zone risk-z-act' + grow(animate, s === 3) + '" style="left:' + TOL + '%;width:' + (100 - TOL) + '%">Act</div>';
      h += "</div>";
      h += '<span class="risk-end" style="left:0">Low risk</span><span class="risk-end" style="right:0">High risk</span>';
      if (s >= 1) h += '<div class="risk-line' + fresh(animate, s === 1) + '" style="left:' + APP + '%"></div><span class="risk-lab down' + fresh(animate, s === 1) + '" style="left:' + APP + '%">Appetite</span>';
      if (s >= 3) h += '<div class="risk-line dashed' + fresh(animate, s === 3) + '" style="left:' + TOL + '%"></div><span class="risk-lab up' + fresh(animate, s === 3) + '" style="left:' + TOL + '%">Threshold</span>';
      if (s >= 4) {
        h += '<div class="risk-dots' + fresh(animate, s === 4) + '">' +
          '<span class="risk-dot" style="left:22%">A</span><span class="risk-dot" style="left:50%">B</span><span class="risk-dot" style="left:80%">C</span></div>';
      }
      put("riskScale", h);
      put("riskScaleCard", SCALE_TEXT[s]);
    },

    register: function (s, animate) {
      var h = '<div class="risk-meter"><div class="risk-meter-name">Inherent risk</div><div class="risk-mtrack"><i class="risk-mbar hi' + grow(animate, s === 0) + '" style="width:' + INH + '%">High</i></div></div>';
      if (s >= 1) {
        h += '<div class="risk-ctrl' + fresh(animate, s === 1) + '">Controls go in: patching, backups, training</div>';
        h += '<div class="risk-meter"><div class="risk-meter-name">Residual risk</div><div class="risk-mtrack"><i class="risk-mbar lo' + grow(animate, s === 1) + '" style="width:' + RES + '%">Low</i>';
        if (s >= 2) h += '<b class="risk-tline' + fresh(animate, s === 2) + '" style="left:' + TOLBAR + '%"><span>Tolerance limit</span></b>';
        h += "</div></div>";
      }
      put("riskMeters", h);
      put("riskMeterText", METER_TEXT[s]);
    },

    maths: function (s, animate) {
      var c7 = s >= 7; // from the wrong answers on, the rows shrink so everything stays on screen
      // left: the loss
      var a = crow("Given", "Asset value (AV), exposure factor (EF) and how often it happens",
        "AV " + money(AV) + ". EF " + Math.round(EF * 100) + "%, the share of the value lost in one incident. Expected once every 4 years.", s === 0, animate, c7);
      if (s >= 1) a += crow("SLE", "Single loss expectancy: the cost of one incident", "AV &times; EF = " + num(AV) + " &times; " + EF.toFixed(2) + " = <strong>" + money(SLE) + "</strong>", s === 1, animate, c7);
      if (s >= 2) a += crow("ARO", "Annualised rate of occurrence: times per year", "Once in 4 years = 1 &divide; 4 = <strong>" + ARO + "</strong> a year", s === 2, animate, c7);
      if (s >= 3) a += crow("ALE", "Annualised loss expectancy: expected loss per year", "SLE &times; ARO = " + num(SLE) + " &times; " + ARO + " = <strong>" + money(ALE) + "</strong> a year", s === 3, animate, c7);
      put("riskCalcA", a);

      // right: is the control worth it
      var b = "";
      if (s < 4) b = '<p class="risk-wait">Next: set a control against this loss.</p>';
      if (s >= 4) b += crow("Control", "A control is proposed", "Costs <strong>" + money(CONTROL) + "</strong> a year. It cuts the ALE to <strong>" + money(ALE_AFTER) + "</strong>.", s === 4, animate, c7);
      if (s >= 5) b += crow("Saving", "Fall in expected loss", "old ALE - new ALE = " + num(ALE) + " - " + num(ALE_AFTER) + " = <strong>" + money(CUT) + "</strong>", s === 5, animate, c7);
      if (s >= 6) b += crow("Net", "Net benefit per year", num(CUT) + " - " + num(CONTROL) + " = <strong>" + money(NET) + "</strong> a year. Positive, so <strong>worth doing</strong>.", s === 6, animate, c7);
      if (s === 6) {
        b += '<div class="risk-bars"><div class="risk-bar-name">Without the control: lose ' + money(ALE) + " a year</div>" +
          '<div class="risk-bar-row"><span class="risk-seg loss" style="width:100%">Expected loss ' + num(ALE) + "</span></div>" +
          '<div class="risk-bar-name">With the control: ' + num(ALE_AFTER) + " + " + num(CONTROL) + " = " + money(WITH_CONTROL) + " a year</div>" +
          '<div class="risk-bar-row"><span class="risk-seg loss" style="width:' + (ALE_AFTER / ALE * 100) + '%">Loss ' + num(ALE_AFTER) + '</span><span class="risk-seg cost" style="width:' + (CONTROL / ALE * 100) + '%">Cost ' + num(CONTROL) + "</span></div>" +
          '<div class="risk-bar-name">Difference: ' + num(ALE) + " - " + num(WITH_CONTROL) + " = " + money(ALE - WITH_CONTROL) + " a year</div></div>";
      }
      put("riskCalcB", b);

      // below: wrong answers and the rule
      var c = "";
      if (s >= 7) {
        c = '<h3 class="risk-h3">The two common wrong answers</h3><div class="risk-wrong">' +
          '<div class="' + fresh(animate, true).trim() + '"><span class="chip bad">Wrong</span><span><strong>' + money(SLE) + '</strong> as the ALE. That is the SLE. It ignores how often.</span></div>' +
          '<div class="' + fresh(animate, true).trim() + '"><span class="chip bad">Wrong</span><span><strong>' + money(CUT) + '</strong> as the net benefit. It forgets the ' + money(CONTROL) + ' a year the control costs.</span></div></div>';
      }
      if (s >= 8) {
        c += '<p class="note' + fresh(animate, true) + '"><strong>The rule:</strong> ALE before, ALE after, then take off the control cost. Positive means worth doing. A control that costs more than the ALE it removes is not.</p>';
      }
      put("riskCalcC", c);
    },

    strategy: function (s, animate) {
      var h = STRATS.map(function (st, i) {
        var n = i + 1;
        var now = s === n;
        var chosen = s === 5 && i === 1;
        var considered = s >= n || s === 5;
        var cls = "risk-s" + (now ? " now" : "") + (chosen ? " chosen" : "") + fresh(animate, now || (s === 5 && i === 1));
        var out = '<div class="' + cls + '"><h3>' + (chosen ? "Chosen: " : "") + st.name + "</h3>" +
          "<p><strong>" + st.does + "</strong></p>" +
          '<p class="risk-clue">Clues: ' + st.clue + "</p>" +
          "<p>Example: " + st.ex + "</p>";
        if (considered) out += '<span class="chip ' + st.vcls + '">' + st.verdict + "</span>";
        return out + "</div>";
      }).join("");
      put("riskStrat", h);
      put("riskStratNote", STRAT_NOTES[s]);
    },

    bia: function (s, animate) {
      // eight o'clock to two o'clock is six hours: the backup is at 0%, the failure at 2 of 6, the restore at 100%
      var failAt = 2 / 6 * 100;
      var h = '<div class="risk-tl-track">';
      if (s >= 1) h += '<div class="risk-span rpo' + grow(animate, s === 1) + '" style="left:0;width:' + failAt + '%">RPO: 2 hours of data</div>';
      if (s >= 2) h += '<div class="risk-span rto' + grow(animate, s === 2) + '" style="left:' + failAt + '%;width:' + (100 - failAt) + '%">RTO: 4 hours down</div>';
      h += "</div>";
      h += '<div class="risk-tl-marks"><span class="risk-mark first"><b>08:00</b>Last good backup</span>' +
        '<span class="risk-mark" style="left:' + failAt + '%"><b>10:00</b>Outage starts</span>' +
        '<span class="risk-mark last" style="left:100%"><b>14:00</b>Service back</span></div>';
      if (s >= 3) {
        h += '<div class="risk-updown' + fresh(animate, s === 3) + '">' +
          '<span class="risk-ud up" style="flex:30 1 0">up</span><span class="risk-ud down">down</span>' +
          '<span class="risk-ud up" style="flex:24 1 0">up</span><span class="risk-ud down">down</span>' +
          '<span class="risk-ud up" style="flex:36 1 0">up</span></div>' +
          '<p class="risk-udkey">The average length of the &ldquo;up&rdquo; stretches is the MTBF. The average length of the &ldquo;down&rdquo; stretches is the MTTR.</p>';
      }
      put("riskTimeline", h);
      put("riskBiaCard", BIA_TEXT[s]);
    },

    ordering: function (s, animate) {
      var placed = PLACED[s];
      var newest = NEWEST[s];
      // the cards stay in the jumbled order of the question, by letter
      var byLetter = ITEMS.map(function (it, i) { return { it: it, stage: i + 1 }; }).sort(function (x, y) { return x.it.letter < y.it.letter ? -1 : 1; });
      var cards = byLetter.map(function (x) {
        var done = placed.indexOf(x.stage) !== -1;
        return '<li class="' + (done ? "placed" : "") + '"><span class="risk-let">' + x.it.letter + "</span><span>" + x.it.html + (done ? " <em>(placed)</em>" : "") + "</span></li>";
      }).join("");
      put("riskOrdCards", cards);
      var slots = ITEMS.map(function (it, i) {
        var n = i + 1;
        if (placed.indexOf(n) === -1) return '<li class="empty"><span class="risk-sn">' + n + '</span><span>empty</span></li>';
        var isNew = newest.indexOf(n) !== -1;
        return '<li class="' + (isNew ? "now" : "") + fresh(animate, isNew) + '"><span class="risk-sn">' + n + "</span><span><strong>" + it.letter + "</strong>: " + it.short + "</span></li>";
      }).join("");
      put("riskOrdSlots", slots);
      put("riskOrdNote", ORD_NOTES[s]);
    },

    incident: function (s, animate) {
      var h = IR.map(function (st, i) {
        var n = i + 1;
        if (n > s) return '<li class="risk-ghost"><b>' + n + "</b></li>";
        var now = n === s;
        var cls = (now ? "now" : "") + (n === 4 && s >= 5 ? " stop" : "") + (n === 5 && s >= 5 ? " clean" : "") + fresh(animate, now);
        var flag = "";
        if (n === 4 && s >= 5) flag = '<span class="risk-flag stop">Contain first</span>';
        if (n === 5 && s >= 5) flag = '<span class="risk-flag clean">Then clean up</span>';
        return '<li class="' + cls.trim() + '"><b>' + n + ". " + st.name + '</b><span class="risk-cl">' + st.clue + "</span>" + flag + "</li>";
      }).join("");
      put("riskIr", h);
      var notes = ["Which comes first: containing the incident, or cleaning it up? Press Next to build the order."];
      IR.forEach(function (st, i) { notes.push("<strong>" + (i + 1) + ". " + st.name + ".</strong> " + st.note); });
      notes[7] = notes[7] + " <strong>Prepare, detect, analyse, contain, eradicate, recover, learn.</strong>";
      put("riskIrNote", notes[s]);
    }
  };

  var waits = {
    title: function () { return 2600; },
    order: function () { return 3000; },
    appetite: function () { return 3800; },
    register: function () { return 3800; },
    maths: function () { return 4200; },
    strategy: function () { return 3800; },
    bia: function () { return 3800; },
    ordering: function () { return 3800; },
    incident: function () { return 3000; },
    slips: function () { return 2800; },
    check: function () { return 2200; }
  };

  Deck.start({ steps: STEPS, draw: draw, waits: waits });
})();

// Worked example of certificates and PKI. Plain script, no dependencies.
// Static slides use data-step reveals in the page. The animated slides below are drawn by pure functions of
// the step: the same step and the same animate flag always give the same output.
(function () {
  "use strict";
  var esc = Deck.esc;

  function put(id, html) { var el = document.getElementById(id); if (el) el.innerHTML = html; }
  function chip(kind, text) { return '<span class="chip ' + kind + '">' + esc(text) + "</span>"; }
  function keyTag(k) {
    if (!k) return "";
    return '<span class="pki-key pki-' + k + '">' + (k === "public" ? "Public key" : "Private key") + "</span>";
  }
  function fresh(on) { return on ? " pki-fresh" : ""; }

  var ARROW_RIGHT = "→", ARROW_LEFT = "←", CROSS = "✕", DOT = "•";

  // ---- two actors with messages between them (keys and ca slides)
  function item(o) {
    return '<li class="pki-item' + (o.hl ? " pki-hl" : "") + fresh(o.fresh) + '">' + keyTag(o.key) + esc(o.text) +
      (o.chip ? " " + chip(o.chip[0], o.chip[1]) : "") + "</li>";
  }
  function actor(a) {
    return '<div class="pki-actor"><h3>' + esc(a.title) + '</h3><p class="pki-sub">' + esc(a.sub) +
      '</p><ul class="pki-items">' + a.items.map(item).join("") + "</ul></div>";
  }
  function msg(m) {
    return '<li class="pki-msg' + (m.bad ? " pki-bad" : "") + fresh(m.fresh) + (m.delay ? " pki-d" + m.delay : "") +
      '"><span class="pki-glyph" aria-hidden="true">' + m.glyph + '</span><span><span class="pki-route">' + esc(m.route) +
      "</span>" + esc(m.text) + (m.chip ? " " + chip(m.chip[0], m.chip[1]) : "") + "</span></li>";
  }
  function msgList(msgs) { return '<ol class="pki-msgs">' + msgs.map(msg).join("") + "</ol>"; }
  function flow(left, msgs, right) {
    return '<div class="pki-flow">' + actor(left) + msgList(msgs) + actor(right) + "</div>";
  }

  // ---- slide 2: the key pair
  var KEYS_NOTES = [
    "The server makes two linked keys. They are a matched set: made together and used together.",
    "The public key is not secret. Anyone can use it to encrypt data for the server, or to check the server&rsquo;s signature.",
    "The private key does the other half. It signs, and it decrypts what was encrypted to the public key. Only the server holds it.",
    "If the private key leaks, anyone can pretend to be donate.example.org. The certificate must be revoked and replaced, using a new key pair."
  ];
  function drawKeys(s, animate) {
    var pub = s >= 1 ? "Shared. Anyone can have it." : "Made as one half of the pair.";
    var priv = s >= 2 ? "Stays on the server. It signs and decrypts." : "Made as the other half of the pair.";
    var left = { title: "Charity server", sub: "donate.example.org", items: [
      { key: "public", text: pub, fresh: animate && s === 1 },
      { key: "private", text: priv, hl: s >= 2, fresh: animate && s === 2 }
    ] };
    var rightItems = [];
    if (s >= 1) rightItems.push({ key: "public", text: "Holds a copy of the server’s public key.", fresh: animate && s === 1 });
    else rightItems.push({ text: "Has nothing from the server yet." });
    if (s >= 3) rightItems.push({ text: "Has no private key.", chip: ["good", "Safe"], fresh: animate && s === 3 });
    var right = { title: "Visitor", sub: "Anyone on the internet", items: rightItems };
    var msgs = [];
    if (s >= 1) msgs.push({ glyph: ARROW_RIGHT, route: "Server to visitor", text: "Public key, shared openly.", fresh: animate && s === 1 });
    if (s >= 3) msgs.push({ glyph: CROSS, bad: true, route: "Server to visitor", text: "Private key: never sent.", chip: ["bad", "Never"], fresh: animate && s === 3 });
    put("keysFlow", flow(left, msgs, right));
    put("keysNote", KEYS_NOTES[s] || "");
  }

  // ---- slide 4: the CA validates and signs
  var CA_NOTES = [
    "The charity wants a certificate for donate.example.org. The server holds a key pair and keeps the private key.",
    "The server sends the CSR. The CA never receives the private key.",
    "The CA checks that the applicant really controls the name. How hard it checks depends on the kind of certificate.",
    "The CA signs with its own private key. Anyone holding the CA&rsquo;s public key can now check that signature.",
    "The certificate binds the public key to the name, and the CA&rsquo;s signature vouches for it. The server installs it and keeps its private key."
  ];
  function drawCa(s, animate) {
    var leftItems = [{ key: "private", text: "Kept on the server." }];
    if (s >= 4) leftItems.push({ text: "Installs the certificate.", chip: ["good", "Done"], fresh: animate && s === 4 });
    var left = { title: "Charity server", sub: "donate.example.org", items: leftItems };
    var rightItems = [{ key: "private", text: "The CA’s own key, closely guarded." }];
    if (s >= 1) rightItems.push({ text: "Receives the CSR: public key and identity only.", fresh: animate && s === 1 });
    if (s >= 2) rightItems.push({
      text: "Checks: does the applicant control donate.example.org?",
      chip: s === 2 ? ["wait", "Checking"] : ["good", "Satisfied"], fresh: animate && s === 2
    });
    if (s >= 3) rightItems.push({ text: "Signs the certificate with the CA’s private key.", hl: true, fresh: animate && s === 3 });
    var right = { title: "Certificate authority", sub: "Example CA", items: rightItems };
    var msgs = [];
    if (s >= 1) msgs.push({ glyph: ARROW_RIGHT, route: "Server to CA", text: "CSR: public key and identity, signed by the server.", fresh: animate && s === 1 });
    if (s >= 4) msgs.push({ glyph: ARROW_LEFT, route: "CA to server", text: "The signed certificate.", fresh: animate && s === 4 });
    put("caFlow", flow(left, msgs, right));
    var cert = "";
    if (s >= 4) {
      cert = '<div class="pki-doc pki-cert' + fresh(animate) + '"><h3>The certificate (X.509)</h3><dl>' +
        "<div><dt>Subject</dt><dd>donate.example.org</dd></div>" +
        "<div><dt>Public key</dt><dd>The server’s public key</dd></div>" +
        "<div><dt>Issuer</dt><dd>Example CA</dd></div>" +
        "<div><dt>Serial number</dt><dd>Unique within that CA. Revocation uses it.</dd></div>" +
        "<div><dt>Valid from and to</dt><dd>A start date and an end date</dd></div>" +
        "<div><dt>CA signature</dt><dd>Made with the CA’s private key</dd></div></dl></div>";
    }
    put("caCert", cert);
    put("caNote", CA_NOTES[s] || "");
  }

  // ---- slide 5: the chain of trust
  var CHAIN_NOTES = [
    "A browser does not trust every CA directly. Trust starts from a list of root certificates already stored in the browser or operating system.",
    "The root certificate is self-signed. The browser trusts it because it is in the trust store, not because anyone else signed it.",
    "The root signs an intermediate CA. The intermediate does the day-to-day signing.",
    "The intermediate signs the certificate for donate.example.org. That is the leaf.",
    "The browser walks up from the leaf. Each signature is checked with the public key of the certificate above, until it reaches a root it already trusts.",
    "The root key is the most valuable key in the chain, so it is often kept offline and used only to sign intermediates. If an intermediate is compromised, it can be revoked without replacing the root."
  ];
  function node(o) {
    if (!o.shown) {
      return '<div class="pki-node pki-empty"><h3>' + esc(o.slot) + "</h3><p>Not drawn yet</p></div>";
    }
    return '<div class="pki-node' + fresh(o.fresh) + '"><h3>' + esc(o.title) + ' <span class="pki-role">' + esc(o.role) + "</span></h3><p>" + esc(o.how) + "</p>" +
      (o.chip ? "<p>" + chip(o.chip[0], o.chip[1]) + "</p>" : "") +
      (o.verify ? '<p class="pki-verify' + fresh(o.vfresh) + (o.vdelay ? " pki-d" + o.vdelay : "") + '">' + esc(o.verify) + " " + chip("good", "Pass") + "</p>" : "") +
      "</div>";
  }
  function link(text) { return '<div class="pki-link">' + (text ? esc(text) : "") + "</div>"; }
  function drawChain(s, animate) {
    var root = node({
      shown: s >= 1, slot: "Root CA", title: "Example Root CA", role: "Root certificate",
      how: "Self-signed. Its private key is kept offline.", chip: ["good", "In the trust store"],
      fresh: animate && s === 1,
      verify: s >= 4 ? "Already trusted, so the walk stops here." : "", vfresh: animate && s === 4, vdelay: 3
    });
    var mid = node({
      shown: s >= 2, slot: "Intermediate CA", title: "Example Issuing CA", role: "Intermediate certificate",
      how: "Signed by the root.", fresh: animate && s === 2,
      verify: s >= 4 ? "Signature checked with the root’s public key." : "", vfresh: animate && s === 4, vdelay: 2
    });
    var leaf = node({
      shown: s >= 3, slot: "Server certificate", title: "donate.example.org", role: "Leaf (server) certificate",
      how: "Signed by the intermediate.", fresh: animate && s === 3,
      verify: s >= 4 ? "Signature checked with the intermediate’s public key." : "", vfresh: animate && s === 4, vdelay: 1
    });
    put("chainViz", '<div class="pki-chain">' + root + link(s >= 2 ? "signs, going down" : "") + mid + link(s >= 3 ? "signs, going down" : "") + leaf + "</div>");

    var side = '<div class="pki-side"><h3>Browser trust store</h3><ul>' +
      (s >= 1 ? "<li>Example Root CA</li>" : "") + "<li>Other roots that came with the browser</li></ul>";
    if (s >= 3) {
      side += "<h3>Sent by the server</h3><ul><li>The leaf certificate</li><li>The intermediate certificate</li></ul>" +
        "<p class=\"muted\">The root is not sent. The browser already has it.</p>";
    }
    put("chainSide", side + "</div>");
    put("chainNote", CHAIN_NOTES[s] || "");
  }

  // ---- slide 6: what the browser checks
  var CHECKS = [
    { name: "Chain", text: "The certificate chains up to a root the browser trusts." },
    { name: "Name", text: "The address, donate.example.org, matches a name in the certificate’s SAN list." },
    { name: "Dates", text: "Today is after the “not before” date and before the “not after” date." },
    { name: "Revocation", text: "The CA has not revoked it. The browser asks by CRL, OCSP or a stapled OCSP answer." },
    { name: "Proof of the private key", text: "The server signs part of the handshake. The browser checks it with the public key in the certificate." }
  ];
  var CHECKS_NOTES = [
    "A visitor opens https://donate.example.org. The server sends its certificate and the browser starts checking.",
    "Chain: the signatures lead up to a root already in the trust store.",
    "Name: the certificate must be for the name the visitor asked for. Browsers match it against the SAN entries.",
    "Dates: the start and end dates are written inside the certificate and signed by the CA.",
    "Revocation: the browser finds out whether the CA has withdrawn this certificate. The next two slides look at this.",
    "Proof: a certificate is public, so anyone can copy it. Only the real server can sign with the private key.",
    "Every check passed, so the connection is trusted. If any one check fails, the browser warns the visitor."
  ];
  function drawChecks(s, animate) {
    var rows = CHECKS.map(function (c, i) {
      var done = s >= i + 1;
      return '<li class="pki-check' + (done ? "" : " pki-pending") + fresh(animate && s === i + 1) + '"><span class="pki-n">' + (i + 1) +
        '</span><span><strong>' + esc(c.name) + ".</strong> " + esc(c.text) + "</span>" +
        (done ? chip("good", "Pass") : chip("wait", "Not checked yet")) + "</li>";
    }).join("");
    put("checksViz", '<ol class="pki-checks">' + rows + "</ol>");
    put("checksResult", s >= 6
      ? '<div class="pki-result' + fresh(animate) + '">' + chip("good", "Secure") + " All five checks passed. The padlock shows.</div>" : "");
    put("checksNote", CHECKS_NOTES[s] || "");
  }

  // ---- slide 7: revoked, yet inside its dates
  var REV_NOTES = [
    "The certificate was issued in month 1 and its dates run to month 12. The dates are written inside it and signed by the CA, so they cannot change.",
    "In month 5 the server’s private key is stolen. Anyone with it can pretend to be donate.example.org.",
    "The CA revokes the certificate. It records the serial number in its revocation data. The certificate itself is unchanged, and it cannot be called back.",
    "In month 6 a visitor connects. A browser that checks only the dates sees Valid, because month 6 is inside month 1 to 12.",
    "The revocation check asks the CA and gets Revoked. The chain still leads to a trusted root, but trusting the root does not undo a revocation. The browser rejects the certificate."
  ];
  function drawRevoked(s, animate) {
    var i, datesBar = "", caBar = "", months = "";
    for (i = 1; i <= 12; i++) {
      var today = s >= 3 && i === 6 ? " pki-today" : "";
      datesBar += '<span class="pki-cell pki-ok' + today + '">Valid</span>';
      var revoked = s >= 2 && i >= 5;
      caBar += '<span class="pki-cell ' + (revoked ? "pki-no" : "pki-ok") + today + '">' + (revoked ? "Revoked" : "Good") + "</span>";
      months += "<span>" + i + (s >= 3 && i === 6 ? " visit" : "") + "</span>";
    }
    put("revViz", '<div class="pki-bars">' +
      '<div class="pki-barlabel">Dates inside the certificate (fixed when it was signed)</div><div class="pki-bar">' + datesBar + "</div>" +
      '<div class="pki-barlabel">What the CA says about it (can change)</div><div class="pki-bar">' + caBar + "</div>" +
      '<div class="pki-months" aria-hidden="true">' + months + "</div>" +
      '<ol class="pki-events"><li>Month 1: the CA issues the certificate.</li>' +
      (s >= 1 ? '<li class="' + fresh(animate && s === 1).trim() + '">Month 5: the private key is stolen.</li>' : "") +
      (s >= 2 ? '<li class="' + fresh(animate && s === 2).trim() + '">Month 5: the CA revokes the certificate.</li>' : "") +
      (s >= 3 ? '<li class="' + fresh(animate && s === 3).trim() + '">Month 6: a visitor connects.</li>' : "") +
      "</ol></div>");
    var v = "";
    if (s >= 3) v += "<li>Check on the dates: " + chip("good", "Valid") + " Month 6 is inside month 1 to 12.</li>";
    if (s >= 4) {
      v += "<li>Check on the chain: " + chip("good", "Pass") + " It still leads to a trusted root.</li>" +
        '<li class="' + fresh(animate).trim() + '">Check on the revocation record: ' + chip("bad", "Revoked") + " Revoked since month 5. Result: " + chip("bad", "Rejected") + "</li>";
    }
    put("revVerdicts", v);
    put("revNote", REV_NOTES[s] || "");
  }

  // ---- slide 8: CRL, OCSP, OCSP stapling
  var METHODS = [
    { name: "CRL", full: "Certificate revocation list", tag: "The browser downloads a list." },
    { name: "OCSP", full: "Online Certificate Status Protocol", tag: "The browser asks live." },
    { name: "OCSP stapling", full: "A signed OCSP answer attached by the server", tag: "The server brings the answer." }
  ];
  var METH_MSGS = [
    [
      { glyph: ARROW_RIGHT, route: "Browser to CA", text: "Fetch the CRL. Its address is written in the certificate." },
      { glyph: ARROW_LEFT, route: "CA to browser", text: "A signed list of revoked serial numbers." },
      { glyph: DOT, route: "In the browser", text: "Looks for this certificate’s serial number on the list. It is there.", chip: ["bad", "Revoked"] }
    ],
    [
      { glyph: ARROW_RIGHT, route: "Browser to OCSP responder", text: "Is the certificate with this serial number still good?" },
      { glyph: ARROW_LEFT, route: "OCSP responder to browser", text: "A signed answer: good, revoked or unknown." },
      { glyph: DOT, route: "In the browser", text: "The answer says revoked.", chip: ["bad", "Revoked"] }
    ],
    [
      { glyph: ARROW_RIGHT, route: "Server to OCSP responder", text: "Ahead of time, the server asks about its own certificate." },
      { glyph: ARROW_LEFT, route: "OCSP responder to server", text: "A signed answer, with a time it is good for." },
      { glyph: ARROW_RIGHT, route: "Server to browser", text: "In the handshake: the certificate and the signed answer together." },
      { glyph: DOT, route: "In the browser", text: "Checks the signature on the answer. It does not need to contact the CA.", chip: ["good", "Good"] }
    ]
  ];
  var METH_NOTES = [
    "A revoked certificate looks fine on its own, so the browser has to ask someone. There are three ways.",
    "CRL. One download covers many certificates and can be reused until the list’s next update. But it is only as fresh as its last publication, and the list can grow large.",
    "OCSP. The answer is about one certificate and is more current than a list. But it needs an extra live request, the responder must be reachable, and it learns which sites the visitor opens.",
    "OCSP stapling. Visitors do not depend on the responder, it is quicker, and the CA does not see who visits. But the answer is only as recent as when the server last fetched it, and the server must support stapling.",
    "Exam shortcut: a list is CRL, a live question is OCSP, the server bringing the answer is stapling."
  ];
  var METH_TABLE = [
    ["CRL", "The browser downloads the list from the CA.", "As fresh as the last publication.", "Can be out of date. Can be large."],
    ["OCSP", "The browser asks the responder about one certificate.", "Close to live.", "Extra request. The responder must be up. It sees which sites are visited."],
    ["OCSP stapling", "The server fetches the signed answer and attaches it.", "As recent as the stapled answer.", "The server must support it. Not live."]
  ];
  function drawMethods(s, animate) {
    put("methCards", '<div class="pki-meths">' + METHODS.map(function (m, i) {
      return '<div class="pki-meth' + (s === i + 1 ? " pki-on" : "") + '"><h3>' + esc(m.name) + "</h3><p>" + esc(m.full) + ".</p><p>" + esc(m.tag) + "</p></div>";
    }).join("") + "</div>");
    var body = "";
    if (s >= 1 && s <= 3) {
      body = msgList(METH_MSGS[s - 1].map(function (m, i) {
        return { glyph: m.glyph, route: m.route, text: m.text, chip: m.chip, fresh: animate, delay: Math.min(i, 3) };
      }));
    } else if (s === 4) {
      body = '<div class="tablewrap"><table class="pki-table"><thead><tr><th>Method</th><th>Who asks</th><th>How fresh</th><th>Weak point</th></tr></thead><tbody>' +
        METH_TABLE.map(function (r) {
          return "<tr><td><strong>" + esc(r[0]) + "</strong></td><td>" + esc(r[1]) + "</td><td>" + esc(r[2]) + "</td><td>" + esc(r[3]) + "</td></tr>";
        }).join("") + "</tbody></table></div>";
    }
    put("methBody", body);
    put("methNote", METH_NOTES[s] || "");
  }

  var STEPS = { title: 3, keys: 3, csr: 4, ca: 4, chain: 5, checks: 6, revoked: 4, methods: 4, types: 4, traps: 7, check: 6 };

  var draw = { keys: drawKeys, ca: drawCa, chain: drawChain, checks: drawChecks, revoked: drawRevoked, methods: drawMethods };

  Deck.start({
    steps: STEPS,
    draw: draw,
    waits: {
      title: function () { return 3600; },
      keys: function () { return 4600; },
      ca: function () { return 4600; },
      chain: function () { return 4800; },
      revoked: function () { return 5200; },
      methods: function (s) { return s >= 1 && s <= 3 ? 6200 : 4600; },
      check: function () { return 3000; }
    }
  });
})();

// Single sign-on and federation walkthrough. Plain script, no dependencies.
// Static slides use data-step reveals. The animated slides (actors, saml, assertion, oauth, oidc) are drawn
// by pure functions of the step: the same step always gives the same page.
(function () {
  var $ = function (id) { return document.getElementById(id); };
  var esc = Deck.esc;

  function setHtml(id, html) { var el = $(id); if (el) el.innerHTML = html; }
  function toggle(id, cls, on) { var el = $(id); if (el) el.classList.toggle(cls, !!on); }
  function chip(kind, text) { return '<span class="chip ' + kind + '">' + text + "</span> "; }

  var STEPS = { title: 2, meaning: 3, actors: 4, saml: 6, assertion: 4, oauth: 6, oidc: 5, compare: 6, traps: 6, check: 6 };

  // ---- sequence diagram: three actors, one message per step
  // actors: [{name, sub}], msgs: [{from, to, text}] with from and to as actor numbers 0 to 2.
  function seq(actors, msgs, step, animate) {
    var cur = step >= 1 && step <= msgs.length ? step - 1 : -1;
    var lit = cur >= 0 ? [msgs[cur].from, msgs[cur].to] : [];
    var h = '<div class="fed-actors">';
    actors.forEach(function (a, i) {
      h += '<div class="fed-actor fed-c' + (i + 1) + (lit.indexOf(i) >= 0 ? " on" : "") + '"><strong>' + esc(a.name) + "</strong><span>" + esc(a.sub) + "</span></div>";
    });
    h += '</div><div class="fed-rows">';
    msgs.forEach(function (m, i) {
      var lo = Math.min(m.from, m.to), hi = Math.max(m.from, m.to);
      var state = i === cur ? "cur" : (i < step ? "past" : "fut");
      var dir = m.to > m.from ? "fed-r" : "fed-l";
      h += '<div class="fed-row ' + state + (state === "cur" && animate ? " fresh" : "") + '"><div class="fed-arrow ' + dir + " fed-s" + lo + hi + '">' +
        '<span class="fed-label"><span class="sr-only">' + esc(actors[m.from].name) + " to " + esc(actors[m.to].name) + ": </span><b>" + (i + 1) + ".</b> " + esc(m.text) + "</span>" +
        '<span class="fed-line"></span></div></div>';
    });
    return h + "</div>";
  }

  function seqDraw(prefix, actors, msgs, notes, extra) {
    return function (s, animate) {
      setHtml(prefix + "-diagram", seq(actors, msgs, s, animate));
      setHtml(prefix + "-note", notes[s] || "");
      if (extra) extra(s);
    };
  }

  // ---- slide: actors
  var ROLES = [
    { name: "User", sub: "Sam, an employee", body: "Wants to reach payroll. Has one company identity.", also: "Also called the principal or subject. In OAuth, the resource owner." },
    { name: "Service provider (SP)", sub: "the payroll app", body: "Offers the service. Does not manage Sam's company password. It relies on someone else to say who Sam is.", also: "In OpenID Connect, the relying party (RP). In OAuth, the client." },
    { name: "Identity provider (IdP)", sub: "the company's sign-in service", body: "Holds the accounts. Checks the password and MFA (multi-factor authentication). Then vouches for Sam.", also: "In OpenID Connect, the OpenID Provider." }
  ];
  var ACTOR_NOTES = [
    "Every federated login has the same three actors. The names change between protocols. The jobs do not.",
    "Sam only wants to get to payroll.",
    "The payroll app is run by another company. It needs to know who Sam is, but it does not want to hold Sam's password.",
    "The identity provider is the only place Sam's password is checked.",
    "The app and the IdP trust each other because someone set that up first. That trust between organisations is federation."
  ];

  // ---- slide: saml
  var SAML_ACTORS = [
    { name: "User", sub: "Sam's browser" },
    { name: "Payroll app", sub: "service provider (SP)" },
    { name: "Identity provider", sub: "the company's IdP" }
  ];
  var SAML_MSGS = [
    { from: 0, to: 1, text: "Opens the payroll app" },
    { from: 1, to: 0, text: "Redirect to the IdP, with a SAML request" },
    { from: 0, to: 2, text: "Arrives at the IdP and signs in" },
    { from: 2, to: 0, text: "Signed XML assertion" },
    { from: 0, to: 1, text: "Browser posts the assertion" },
    { from: 1, to: 0, text: "Signature checked, Sam let in" }
  ];
  var SAML_NOTES = [
    "SAML (Security Assertion Markup Language) is the classic browser flow. Before it starts, the app and the IdP were set up to trust each other. The app holds the IdP's public key.",
    "Sam opens the payroll app. The app has no session for Sam yet.",
    "The app does not ask for a password. It sends Sam's browser to the IdP, carrying a SAML request.",
    "Sam signs in at the IdP, with MFA if the company requires it. The app never sees the password.",
    "The IdP builds a SAML assertion, an XML statement about Sam, and signs it with its private key. It goes back through the browser.",
    "The browser hands the assertion to the app.",
    "The app checks the signature with the IdP's public key. It also checks that the assertion is meant for it and has not expired. Then it lets Sam in."
  ];

  // ---- slide: assertion
  var FIELDS = [
    { k: "Issuer", v: "The company's IdP", g: 2 },
    { k: "Subject", v: "sam@example.com", g: 1 },
    { k: "Audience", v: "The payroll app only", g: 3 },
    { k: "Valid", v: "For a few minutes", g: 3 },
    { k: "Attributes", v: "role: employee", g: 1 },
    { k: "Signature", v: "Made with the IdP's private key", g: 2 }
  ];
  var ASSERT_NOTES = [
    "A SAML assertion is the IdP's statement about the user. This is a simplified view of one.",
    chip("good", "Stops tampering") + "Change Sam to an administrator, or change the role, and the signature no longer matches. The app rejects it.",
    chip("good", "Stops forgery") + "Only the IdP holds the private key. An attacker cannot make an assertion the app will accept.",
    chip("good", "Limits reuse") + "The signature covers the audience and the time limit, so nobody can change them. An assertion meant for another app, or one that has expired, is rejected.",
    chip("wait", "Does not hide anything") + "A signature proves where the assertion came from and that it was not changed. It does not make it secret. TLS protects it on the way."
  ];

  // ---- slide: oauth
  var OAUTH_ACTORS = [
    { name: "User", sub: "Sam, the resource owner" },
    { name: "Payroll app", sub: "the client" },
    { name: "Calendar service", sub: "authorisation server and API" }
  ];
  var OAUTH_MSGS = [
    { from: 1, to: 0, text: "Asks to read your calendar" },
    { from: 0, to: 2, text: "Signs in and clicks Allow" },
    { from: 2, to: 1, text: "Access token, scope: read calendar" },
    { from: 1, to: 2, text: "Calls the API with the token" },
    { from: 2, to: 1, text: "Calendar entries only" }
  ];
  var OAUTH_NOTES = [
    "The payroll app wants to show pay dates next to Sam's meetings. That means reading Sam's calendar, which another service holds.",
    "The app sends Sam to the calendar service and names what it wants, called the scope: read the calendar.",
    "Sam signs in to the calendar service and sees what is being asked. Sam clicks Allow. The password goes to the calendar service only.",
    "The service gives the app an access token. In the usual flow the app first gets a short-lived code through the browser, then swaps it for the token. The token is limited by scope and expires.",
    "The app calls the calendar API and shows the token.",
    "The API checks the token and its scope. The app gets calendar entries, not Sam's email or password.",
    "The token says what the app may do. It does not say who Sam is. OAuth on its own is not a login."
  ];

  // ---- slide: oidc
  var OIDC_ACTORS = [
    { name: "User", sub: "Sam" },
    { name: "Payroll app", sub: "relying party (RP)" },
    { name: "Identity provider", sub: "OpenID Provider" }
  ];
  var OIDC_MSGS = [
    { from: 1, to: 0, text: "Redirect, scope: openid" },
    { from: 0, to: 2, text: "Signs in and allows" },
    { from: 2, to: 1, text: "ID token and access token" },
    { from: 1, to: 0, text: "Token checked, Sam signed in" }
  ];
  var OIDC_NOTES = [
    "OpenID Connect is a thin layer on top of OAuth 2.0. It uses the same kind of redirect flow, with one extra result.",
    "The app sends Sam to the IdP and asks for the scope openid. That one word turns an OAuth request into an OpenID Connect request.",
    "Sam signs in at the IdP. The password goes to the IdP only.",
    "The IdP returns an ID token, a signed JSON Web Token that says who signed in, when, and for which app. An access token comes too, for any API calls.",
    "The app checks the signature, the issuer and that the token was meant for it. Then it signs Sam in.",
    "OpenID Connect is OAuth 2.0 plus an identity layer. Clue: prove who someone is on top of OAuth."
  ];

  var draw = {
    actors: function (s) {
      var h = '<div class="fed-roles">';
      ROLES.forEach(function (r, i) {
        var shown = s >= i + 1;
        h += '<div class="card fed-role' + (s === i + 1 ? " on" : "") + (shown ? "" : " fed-dim") + '"><h3>' + esc(r.name) + '</h3><p class="muted">' + esc(r.sub) + "</p>" +
          (shown ? "<p>" + esc(r.body) + '</p><p class="muted">' + esc(r.also) + "</p>" : "") + "</div>";
      });
      h += "</div>";
      h += '<div class="fed-trust' + (s >= 4 ? " on" : " fed-hide") + '">Trust set up in advance: the app is told which IdP to believe</div>';
      setHtml("fed-actors-diagram", h);
      setHtml("fed-actors-note", ACTOR_NOTES[s] || "");
    },
    saml: seqDraw("fed-saml", SAML_ACTORS, SAML_MSGS, SAML_NOTES),
    assertion: function (s) {
      var h = '<div class="fed-assert"><dl>';
      FIELDS.forEach(function (f) {
        h += '<div class="fed-field' + (s === f.g ? " on" : "") + '"><dt>' + esc(f.k) + "</dt><dd>" + esc(f.v) + "</dd></div>";
      });
      h += "</dl></div>";
      setHtml("fed-assertion-diagram", h);
      setHtml("fed-assertion-note", ASSERT_NOTES[s] || "");
    },
    oauth: seqDraw("fed-oauth", OAUTH_ACTORS, OAUTH_MSGS, OAUTH_NOTES, function (s) {
      setHtml("fed-oauth-verdict", s >= 6 ? chip("bad", "Authorisation only, not proof of who Sam is") : "");
    }),
    oidc: seqDraw("fed-oidc", OIDC_ACTORS, OIDC_MSGS, OIDC_NOTES, function (s) {
      toggle("fed-oidc-stack", "fed-hide", s < 5);
    })
  };

  function slow() { return 5200; }
  Deck.start({
    steps: STEPS,
    draw: draw,
    waits: { actors: slow, saml: slow, assertion: slow, oauth: slow, oidc: slow }
  });
})();

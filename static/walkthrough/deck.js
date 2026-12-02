// Shared slideshow engine for the walkthrough pages. Plain script, no dependencies.
//
// A page has <section class="slide" data-id="..."> elements, buttons #prev #play #next, #count, #dots and #caption.
// Elements marked data-step="n" appear once the slide reaches step n. A deck can also draw a slide itself:
//
//   Deck.start({
//     steps: { slideId: lastStepNumber, ... },          // slides not listed have no steps
//     draw:  { slideId: function (step, animate, token, tools) { ... } },  // called on every step; must be a pure
//                                                      // function of the step. animate is true only going forward
//     waits: { slideId: function (step) { return ms; } } // optional: how long Play stays on a step
//   });
//
// tools.later(token, ms, fn) runs fn after ms, but only if the learner has not moved on in the meantime.
(function () {
  document.documentElement.classList.add("js");
  var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  var token = 0;

  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function later(tok, ms, fn) {
    if (reduce) { fn(); return; }
    setTimeout(function () { if (tok === token) fn(); }, ms);
  }

  function start(cfg) {
    var slides = Array.prototype.slice.call(document.querySelectorAll(".slide"));
    var ids = slides.map(function (s) { return s.getAttribute("data-id"); });
    var steps = cfg.steps || {};
    var draw = cfg.draw || {};
    var waits = cfg.waits || {};
    var cur = 0, step = 0, playing = false, timer = null;
    var dots = $("dots");
    dots.innerHTML = slides.map(function () { return "<i></i>"; }).join("");
    Array.prototype.forEach.call(dots.children, function (d, i) { d.addEventListener("click", function () { stop(); go(i, 0, false); }); });

    function maxStep(i) { return steps[ids[i]] || 0; }

    function go(i, s, animate) {
      token++;
      cur = i; step = s;
      slides.forEach(function (el, k) { el.classList.toggle("active", k === i); });
      var el = slides[i];
      Array.prototype.forEach.call(el.querySelectorAll("[data-step]"), function (n) {
        n.classList.toggle("shown", Number(n.getAttribute("data-step")) <= s);
      });
      var fn = draw[ids[i]];
      if (fn) fn(s, animate, token, { later: later, esc: esc, $: $ });
      Array.prototype.forEach.call(dots.children, function (d, k) { d.classList.toggle("on", k === i); });
      $("count").textContent = (i + 1) + " of " + slides.length;
      $("prev").disabled = i === 0 && s === 0;
      $("next").disabled = i === slides.length - 1 && s >= maxStep(i);
      var h = el.querySelector("h1, h2");
      $("caption").textContent = (h ? h.textContent : "") + ", step " + s + " of " + maxStep(i);
    }
    function next() {
      if (step < maxStep(cur)) go(cur, step + 1, true);
      else if (cur < slides.length - 1) go(cur + 1, 0, true);
      else stop();
    }
    function prev() {
      if (step > 0) go(cur, step - 1, false);
      else if (cur > 0) go(cur - 1, maxStep(cur - 1), false);
    }
    function stop() { playing = false; clearTimeout(timer); $("play").setAttribute("aria-pressed", "false"); $("play").textContent = "Play"; }
    function run() {
      if (!playing) return;
      if (cur === slides.length - 1 && step >= maxStep(cur)) { stop(); return; }
      next();
      var w = waits[ids[cur]];
      timer = setTimeout(run, w ? w(step) : 4200);
    }
    $("next").addEventListener("click", function () { stop(); next(); });
    $("prev").addEventListener("click", function () { stop(); prev(); });
    $("play").addEventListener("click", function () {
      if (playing) { stop(); return; }
      if (cur === slides.length - 1 && step >= maxStep(cur)) go(0, 0, false);
      playing = true; $("play").setAttribute("aria-pressed", "true"); $("play").textContent = "Pause";
      timer = setTimeout(run, 900);
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "ArrowRight" || e.key === "PageDown" || e.key === " ") { e.preventDefault(); stop(); next(); }
      else if (e.key === "ArrowLeft" || e.key === "PageUp") { e.preventDefault(); stop(); prev(); }
      else if (e.key === "Home") { stop(); go(0, 0, false); }
      else if (e.key === "p" || e.key === "P") { $("play").click(); }
    });
    go(0, 0, false);
  }

  window.Deck = { start: start, esc: esc };
})();

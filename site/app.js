// Redstring site: example, install and chart tabs, copy buttons, red strings. No dependencies.
// All content is in index.html; this file only switches it. draw() is ported from the design file.
(function () {
  "use strict";

  var still = false;
  try { still = window.matchMedia("(prefers-reduced-motion: reduce)").matches; } catch (e) {}

  // Tablist: click and arrow/Home/End keys (automatic activation), roving tabindex.
  function tablist(list, onSelect) {
    var tabs = [].slice.call(list.querySelectorAll('[role="tab"]'));
    function select(j, focus) {
      tabs.forEach(function (t, i) {
        var on = i === j;
        t.setAttribute("aria-selected", on ? "true" : "false");
        t.tabIndex = on ? 0 : -1;
      });
      if (focus) tabs[j].focus();
      onSelect(j);
    }
    tabs.forEach(function (tab, i) {
      tab.addEventListener("click", function () { if (tab.getAttribute("aria-selected") !== "true") select(i, false); });
      tab.addEventListener("keydown", function (ev) {
        var n = tabs.length, j = null;
        if (ev.key === "ArrowRight" || ev.key === "ArrowDown") j = (i + 1) % n;
        else if (ev.key === "ArrowLeft" || ev.key === "ArrowUp") j = (i - 1 + n) % n;
        else if (ev.key === "Home") j = 0;
        else if (ev.key === "End") j = n - 1;
        if (j === null) return;
        ev.preventDefault();
        select(j, true);
      });
    });
  }

  function showPanel(ids, j) {
    ids.forEach(function (id, i) { document.getElementById(id).hidden = i !== j; });
  }

  // True if the path passes through a line of text in `said` (citation pins excepted).
  function crossesText(path, said, box) {
    var rects = [], tw = document.createTreeWalker(said, NodeFilter.SHOW_TEXT), n, r = document.createRange();
    while ((n = tw.nextNode())) {
      if (!n.textContent.trim() || n.parentNode.closest(".cite")) continue;
      r.selectNodeContents(n);
      [].push.apply(rects, [].slice.call(r.getClientRects()));
    }
    var len = path.getTotalLength();
    for (var s = 0; s <= len; s += 3) {
      var z = box.width / stage.offsetWidth || 1, pt = path.getPointAtLength(s), x = pt.x * z + box.left, y = pt.y * z + box.top;
      for (var k = 0; k < rects.length; k++) {
        var q = rects[k];
        if (x > q.left + 1 && x < q.right - 1 && y > q.top + 1 && y < q.bottom - 1) return true;
      }
    }
    return false;
  }

  // Red strings: from the first two citation pins of the visible example to their highlighted lines.
  var stage = document.querySelector(".stage");
  function draw(animate) {
    var st = stage;
    if (!st || !st.offsetWidth) return;
    var cs = st.querySelector(".case:not([hidden])");
    if (!cs) return;
    var box = st.getBoundingClientRect();
    var z = box.width / st.offsetWidth || 1;
    var pins = cs.querySelectorAll("[data-pin]");
    for (var i = 0; i < 2; i++) {
      var path = st.querySelector('[data-t="' + i + '"]');
      var end = st.querySelector('[data-e="' + i + '"]');
      var pin = pins[i];
      var src = pin && cs.querySelector('[data-src="' + pin.getAttribute("data-pin") + '"]');
      if (!path || !end) continue;
      if (!src) { path.removeAttribute("d"); end.setAttribute("cx", -20); end.setAttribute("cy", -20); continue; }
      var a = pin.getBoundingClientRect(), b = src.getClientRects()[0];
      var block = src.closest(".doc").getBoundingClientRect();
      // Citations on the same line as this pin: start the string under the pin, not beside it.
      var mates = [].filter.call(pin.closest("p,li").querySelectorAll(".cite"), function (m) { return Math.abs(m.getBoundingClientRect().top - a.top) < 4; }).length;
      var low = mates > 1;
      var x1 = ((low ? a.left + a.width / 2 : a.right) - box.left) / z, y1 = ((low ? a.bottom : a.top + a.height / 2) - box.top) / z;
      var col = (pin.closest(".said").getBoundingClientRect().right - box.left) / z;
      var x2 = (block.left - box.left) / z, y2 = (b.top + b.height / 2 - box.top) / z;
      var dx = x2 - x1, sag = 18 + Math.abs(dx) * 0.06;
      var c = [x1 + dx * 0.4, y1 + sag, x1 + dx * 0.62, y2 + sag];
      if (low) { c = [x1 + 14, y1 + 52, x1 + dx * 0.55, y2 + 34]; }
      if (low && y2 < y1) { c = [col + 62, y1 + 58, col + 22, y2 + 4]; }
      path.setAttribute("d", "M" + x1 + " " + y1 + " C" + c.join(" ") + " " + x2 + " " + y2);
      // Not in the design: if the design's curve runs through the answer text (a lone pin well below its target,
      // seen at 1024px), climb in the gutter right of the answer column instead.
      if (!low && y2 < y1 && crossesText(path, pin.closest(".said"), box)) {
        c = [col + 62, y1 + 30, col + 40, y2 + 4];
        path.setAttribute("d", "M" + x1 + " " + y1 + " C" + c.join(" ") + " " + x2 + " " + y2);
      }
      end.setAttribute("cx", x2); end.setAttribute("cy", y2);
      if (animate && !still && path.animate) {
        var len = path.getTotalLength();
        path.animate([{ strokeDasharray: len + " " + len, strokeDashoffset: len }, { strokeDasharray: len + " " + len, strokeDashoffset: 0 }], { duration: 520, delay: i * 140, easing: "cubic-bezier(.3,.6,.2,1)", fill: "backwards" });
        end.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 120, delay: 480 + i * 140, fill: "backwards" });
      }
    }
  }
  var ready = false; // no strings until the first, animated draw
  function redraw() { if (ready) draw(false); }

  // Examples.
  var qs = document.querySelector(".qs");
  if (qs) tablist(qs, function (j) {
    showPanel(["ex0", "ex1", "ex2", "ex3"], j);
    setTimeout(function () { draw(true); }, 40);
  });

  // Install tabs.
  var clients = document.querySelector(".clients");
  if (clients) tablist(clients, function (j) { showPanel(["c0", "c1", "c2", "c3"], j); });

  // Chart: Redstring, search agent, vector search, no documents (docs/phase7_results.md).
  var data = [[82.2, 70.5, 68.0, 49.4], [77.1, 65.6, 48.5, 29.7], [73.9, 62.3, 55.7, 38.6], [93.1, 93.0, 91.9, 79.2], [83.3, 39.8, 82.5, 45.8]];
  var notes = ["All question types, in the test set’s own mix.", "Comparing what two or more articles say.", "What came first, and what changed between dates.", "Working out which person or company several articles describe. Every system does well here.", "The right response is to decline; the score is how often each one did."];
  var kinds = document.querySelector(".kinds");
  if (kinds) tablist(kinds, function (k) {
    var rows = document.querySelectorAll(".chart .r");
    data[k].forEach(function (n, i) {
      var v = n.toFixed(1) + "%";
      rows[i].querySelector(".t div").style.width = v;
      rows[i].querySelector(".v").textContent = v;
    });
    document.getElementById("kind-note").textContent = notes[k];
    document.getElementById("chart").setAttribute("aria-labelledby", "tab-k" + k);
  });

  // Copy buttons: "Copied" on the button and for screen readers; nothing happens if the clipboard is blocked.
  var live = document.getElementById("live");
  [].forEach.call(document.querySelectorAll("[data-copy]"), function (btn) {
    var label = btn.querySelector("[data-label]") || btn;
    var timer = null;
    btn.addEventListener("click", function () {
      var text = btn.getAttribute("data-copy");
      try {
        if (!navigator.clipboard || !navigator.clipboard.writeText) return;
        navigator.clipboard.writeText(text).then(function () {
          label.textContent = "Copied";
          if (live) { live.textContent = ""; setTimeout(function () { live.textContent = "Copied"; }, 30); }
          clearTimeout(timer);
          timer = setTimeout(function () { label.textContent = "Copy"; }, 1600);
        }, function () {});
      } catch (e) {}
    });
  });

  // Strings: animate once fonts are in (or after 1 s), redraw on resize and late font swaps.
  if (stage) {
    var first = false;
    var go = function () { if (!first) { first = true; ready = true; draw(true); } else { redraw(); } };
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(go);
    setTimeout(go, 1000);
    if (window.ResizeObserver) new ResizeObserver(redraw).observe(stage);
    else window.addEventListener("resize", redraw);
    window.addEventListener("load", redraw);
  }
})();

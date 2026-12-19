// Redstring site behaviour: hero walkthrough, install tabs, copy buttons. No dependencies.
(function () {
  "use strict";

  var reduce = false;
  try { reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches; } catch (e) {}

  // Roving tabindex + arrow keys for a tablist; `select(i)` activates tab i.
  function tablistKeys(tabs, select) {
    tabs.forEach(function (tab, i) {
      tab.addEventListener("keydown", function (ev) {
        var n = tabs.length, j = null;
        if (ev.key === "ArrowRight" || ev.key === "ArrowDown") j = (i + 1) % n;
        else if (ev.key === "ArrowLeft" || ev.key === "ArrowUp") j = (i - 1 + n) % n;
        else if (ev.key === "Home") j = 0;
        else if (ev.key === "End") j = n - 1;
        if (j === null) return;
        ev.preventDefault();
        select(j);
        tabs[j].focus();
      });
    });
  }

  function setTabs(tabs, active) {
    tabs.forEach(function (t, i) {
      t.setAttribute("aria-selected", i === active ? "true" : "false");
      t.tabIndex = i === active ? 0 : -1;
    });
  }

  /* ---------- Hero walkthrough ---------- */
  var stageTabs = Array.prototype.slice.call(document.querySelectorAll(".stagebtn"));
  var panel = document.getElementById("demo-panel");
  var nextBtn = document.getElementById("demo-next");
  var caption = document.getElementById("demo-caption");
  var captions = [
    "Your question, in plain words.",
    "One quick LLM call splits it into focused searches, one per document it names.",
    "Each search runs locally and returns passages from the right file, with lines.",
    "Real Redstring 0.3.0 answer from a sample folder; trimmed, citation numbers simplified."
  ];
  var stage = 3, timer = null;

  function renderStage() {
    setTabs(stageTabs, stage);
    panel.setAttribute("aria-labelledby", stageTabs[stage].id);
    panel.querySelectorAll("[data-show]").forEach(function (el) { el.hidden = stage < +el.dataset.show; });
    panel.querySelectorAll("[data-wait]").forEach(function (el) { el.hidden = stage >= +el.dataset.wait; });
    nextBtn.textContent = stage >= 3 ? "Replay" : "Next \u2192";
    caption.textContent = captions[stage];
    // Keep the active tab visible when the bar scrolls sideways (phones); never scroll the page.
    var t = stageTabs[stage], bar = t.parentNode, x = t.offsetLeft - bar.offsetLeft;
    if (x < bar.scrollLeft) bar.scrollLeft = x;
    else if (x + t.offsetWidth > bar.scrollLeft + bar.clientWidth) bar.scrollLeft = x + t.offsetWidth - bar.clientWidth;
  }
  function stopAuto() { if (timer) { clearInterval(timer); timer = null; } }
  function goStage(i) { stopAuto(); stage = i; renderStage(); }

  stageTabs.forEach(function (tab, i) { tab.addEventListener("click", function () { goStage(i); }); });
  tablistKeys(stageTabs, goStage);
  nextBtn.addEventListener("click", function () { goStage(stage >= 3 ? 0 : stage + 1); });

  if (!reduce) {
    stage = 0;
    timer = setInterval(function () {
      if (stage >= 3) { stopAuto(); return; }
      stage += 1;
      renderStage();
    }, 1700);
  }
  renderStage();

  /* ---------- Install tabs ---------- */
  var clients = {
    "claude-desktop": { title: "Connect a folder", cmd: "redstring setup claude-desktop ~/Documents/papers", note: "Adds Redstring to Claude Desktop and keeps a backup of your config. Quit and reopen Claude Desktop.", ask: "In a new chat: \"Search my documents and compare the design paper with the Dec 2 notes. Cite lines.\"" },
    "claude-code": { title: "Connect a folder", cmd: "redstring setup claude-code ~/Documents/papers", note: "Available in all your projects. Start a new session to load the tools.", ask: "Ask in any session, e.g. \"Use redstring to find what the pilot plan says about recovery, with pages.\"" },
    "cursor": { title: "Connect a folder", cmd: "redstring setup cursor ~/Documents/papers", note: "Adds Redstring to ~/.cursor/mcp.json and keeps a backup. Restart Cursor.", ask: "Ask Cursor\u2019s agent to search your documents; it calls Redstring\u2019s tools." },
    "terminal": { title: "Index a folder and ask", cmd: "cd ~/Documents/papers\nredstring index .\nredstring ask \"How did the cache choice change after the design paper?\"", note: "For ask, set a provider key first: GROQ_API_KEY, WANDB_API_KEY or OPENROUTER_API_KEY.", ask: "Answers print with [n] citations mapped to file and line, or page for PDFs." }
  };
  var clientTabs = Array.prototype.slice.call(document.querySelectorAll(".client"));
  var byId = function (id) { return document.getElementById(id); };

  function selectClient(i) {
    var tab = clientTabs[i], id = tab.dataset.client, c = clients[id];
    setTabs(clientTabs, i);
    byId("install-panel").setAttribute("aria-labelledby", tab.id);
    byId("install-cmd").textContent = id === "terminal" ? "pip install \"redstring-kg[pdf,docx]\"" : "pip install \"redstring-kg[mcp,pdf,docx]\"";
    byId("step2-title").textContent = c.title;
    byId("setup-cmd").textContent = c.cmd;
    byId("setup-note").textContent = c.note;
    byId("ask-note").textContent = c.ask;
    byId("win-note").hidden = id === "terminal";
  }
  clientTabs.forEach(function (tab, i) { tab.addEventListener("click", function () { selectClient(i); }); });
  tablistKeys(clientTabs, selectClient);

  /* ---------- Copy buttons ---------- */
  document.querySelectorAll(".copybtn").forEach(function (btn) {
    var reset = null;
    btn.addEventListener("click", function () {
      var text = byId(btn.dataset.copyTarget).textContent;
      try { if (navigator.clipboard) navigator.clipboard.writeText(text).catch(function () {}); } catch (e) {}  // fail silently
      btn.textContent = "Copied \u2713";
      btn.classList.add("copied");
      clearTimeout(reset);
      reset = setTimeout(function () { btn.textContent = "Copy"; btn.classList.remove("copied"); }, 1600);
    });
  });
})();

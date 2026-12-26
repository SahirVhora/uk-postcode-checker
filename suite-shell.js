(function () {
  "use strict";

  var STATE_KEY = "ukpc-suite-state";
  var THEME_KEY = "ukpc-color-scheme";

  var PAGES = [
    { href: "index.html", label: "Postcode Lookup" },
    { href: "compare.html", label: "Compare Two" },
    { href: "shortlist.html", label: "Area Shortlist" },
    { href: "homefinder.html", label: "Home Finder & SDLT" },
    { href: "ethnicity.html", label: "Ethnicity Explorer" },
    { href: "dossier.html", label: "Buyer Dossier (PDF)" },
  ];

  function currentPage() {
    var name = (window.location.pathname.split("/").pop() || "index.html").toLowerCase();
    return name === "" ? "index.html" : name;
  }

  function normPostcode(raw) {
    return String(raw || "").trim().toUpperCase().replace(/\s+/g, " ");
  }

  function loadSuiteState() {
    try {
      var parsed = JSON.parse(window.localStorage.getItem(STATE_KEY) || "{}");
      if (!parsed || typeof parsed !== "object") return { activePostcode: "", saved: [] };
      var saved = Array.isArray(parsed.saved)
        ? parsed.saved.filter(function (s) { return s && typeof s.postcode === "string"; })
        : [];
      return {
        activePostcode: normPostcode(parsed.activePostcode),
        saved: saved,
        updatedAt: parsed.updatedAt || "",
      };
    } catch (err) {
      return { activePostcode: "", saved: [] };
    }
  }

  function saveSuiteState(state) {
    state.updatedAt = new Date().toISOString();
    try {
      window.localStorage.setItem(STATE_KEY, JSON.stringify(state));
    } catch (err) {}
    return state;
  }

  function setActivePostcode(raw) {
    var pc = normPostcode(raw);
    if (!pc || pc.length < 2) return;
    var state = loadSuiteState();
    state.activePostcode = pc;
    saveSuiteState(state);
    refreshPinLabel(state);
  }

  function pinPostcode(raw) {
    var pc = normPostcode(raw);
    if (!pc || pc.length < 2) return loadSuiteState();
    var state = loadSuiteState();
    state.activePostcode = pc;
    var exists = state.saved.some(function (s) { return normPostcode(s.postcode) === pc; });
    if (!exists) {
      state.saved.unshift({ postcode: pc, savedAt: new Date().toISOString() });
    }
    saveSuiteState(state);
    refreshTrayUI();
    return state;
  }

  function removePostcode(pc) {
    var target = normPostcode(pc);
    var state = loadSuiteState();
    state.saved = state.saved.filter(function (s) { return normPostcode(s.postcode) !== target; });
    saveSuiteState(state);
    refreshTrayUI();
  }

  function getMeta() {
    return document.querySelector('meta[name="color-scheme"]');
  }

  function osDark() {
    return Boolean(window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
  }

  function applyTheme(stored) {
    var meta = getMeta();
    if (stored === "light" || stored === "dark") {
      if (meta) meta.setAttribute("content", stored);
      document.documentElement.setAttribute("data-theme", stored);
    } else {
      if (meta) meta.setAttribute("content", "light dark");
      document.documentElement.removeAttribute("data-theme");
    }
  }

  function initThemeFromStorage() {
    var stored = null;
    try {
      var val = window.localStorage.getItem(THEME_KEY);
      if (val === "light" || val === "dark") stored = val;
    } catch (err) {}
    applyTheme(stored);
  }

  function toggleTheme() {
    var meta = getMeta();
    var content = meta ? meta.getAttribute("content") : "light dark";
    var rendered = content === "dark" || content === "light" ? content : (osDark() ? "dark" : "light");
    var target = rendered === "dark" ? "light" : "dark";
    var matchesOs = (target === "dark" && osDark()) || (target === "light" && !osDark());
    var nextStored = matchesOs ? null : target;
    try {
      if (nextStored) window.localStorage.setItem(THEME_KEY, nextStored);
      else window.localStorage.removeItem(THEME_KEY);
    } catch (err) {}
    applyTheme(nextStored);
  }

  function currentPageInputValue() {
    var candidates = [
      document.getElementById("postcodeInput"),
      document.getElementById("postcode-input"),
      document.getElementById("first"),
    ];
    for (var i = 0; i < candidates.length; i += 1) {
      if (candidates[i] && candidates[i].value.trim()) return normPostcode(candidates[i].value);
    }
    return loadSuiteState().activePostcode || "";
  }

  function refreshPinLabel(state) {
    var el = document.getElementById("ukpc-pin-label");
    if (!el) return;
    var active = state.activePostcode;
    el.textContent = active ? "Save " + active : "Save Area";
  }

  function refreshTrayUI() {
    var state = loadSuiteState();
    var countEl = document.getElementById("ukpc-tray-count");
    if (countEl) countEl.textContent = String(state.saved.length);
    refreshPinLabel(state);

    var list = document.getElementById("ukpc-tray-list");
    if (!list) return;
    list.replaceChildren();

    if (!state.saved.length) {
      var empty = document.createElement("p");
      empty.textContent = "No shortlisted postcodes yet. Enter a postcode on any page and click Save Area.";
      list.appendChild(empty);
      return;
    }

    state.saved.forEach(function (item) {
      var pc = normPostcode(item.postcode);
      var row = document.createElement("div");
      row.className = "ukpc-tray-item";
      var strong = document.createElement("strong");
      strong.textContent = pc;

      var links = document.createElement("div");
      links.className = "ukpc-tray-links";
      [
        ["Lookup", "index.html?postcode=" + encodeURIComponent(pc)],
        ["Census", "ethnicity.html?postcode=" + encodeURIComponent(pc)],
        ["SDLT", "homefinder.html?postcode=" + encodeURIComponent(pc)],
      ].forEach(function (pair) {
        var a = document.createElement("a");
        a.className = "ukpc-pill-btn";
        a.href = pair[1];
        a.textContent = pair[0];
        a.addEventListener("click", function () { setActivePostcode(pc); });
        links.appendChild(a);
      });
      var rm = document.createElement("button");
      rm.type = "button";
      rm.className = "ukpc-pill-btn";
      rm.textContent = "Remove";
      rm.addEventListener("click", function () { removePostcode(pc); });
      links.appendChild(rm);

      row.append(strong, links);
      list.appendChild(row);
    });
  }

  function installLightDismissFallback(dialog) {
    if (!dialog || "closedBy" in HTMLDialogElement.prototype) return;
    function outside(e) {
      var r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    }
    var pressedOutside = false;
    dialog.addEventListener("pointerdown", function (e) { pressedOutside = outside(e); });
    dialog.addEventListener("pointerup", function (e) {
      if (pressedOutside && outside(e)) dialog.close();
    });
  }

  function buildSuiteBar() {
    // Avoid injecting duplicate bar inside compare.html iframes when embedded
    if (window.self !== window.top) return;
    if (document.querySelector(".ukpc-suite-bar")) return;

    var page = currentPage();
    var bar = document.createElement("header");
    bar.className = "ukpc-suite-bar no-print";
    bar.setAttribute("role", "banner");

    var brand = document.createElement("a");
    brand.className = "ukpc-brand";
    brand.href = "index.html";
    brand.innerHTML = '<span class="ukpc-brand-dot" aria-hidden="true"></span><span>UK Property Suite</span>';

    var nav = document.createElement("nav");
    nav.className = "ukpc-nav";
    nav.setAttribute("aria-label", "UK Property Suite");
    PAGES.forEach(function (p) {
      var a = document.createElement("a");
      a.href = p.href;
      a.textContent = p.label;
      if (p.href === page) a.setAttribute("aria-current", "page");
      nav.appendChild(a);
    });

    var actions = document.createElement("div");
    actions.className = "ukpc-actions";

    var pinBtn = document.createElement("button");
    pinBtn.type = "button";
    pinBtn.className = "ukpc-btn";
    pinBtn.id = "ukpc-pin-btn";
    pinBtn.innerHTML = '<span id="ukpc-pin-label">Save Area</span>';
    pinBtn.addEventListener("click", function () {
      var pc = currentPageInputValue();
      if (pc) pinPostcode(pc);
      else openTray();
    });

    var trayBtn = document.createElement("button");
    trayBtn.type = "button";
    trayBtn.className = "ukpc-btn";
    trayBtn.id = "ukpc-tray-btn";
    trayBtn.setAttribute("aria-haspopup", "dialog");
    trayBtn.innerHTML = '<span>Shortlist</span><span id="ukpc-tray-count" class="ukpc-count">0</span>';
    trayBtn.addEventListener("click", openTray);

    var themeBtn = document.createElement("button");
    themeBtn.type = "button";
    themeBtn.className = "ukpc-btn";
    themeBtn.id = "ukpc-theme-toggle";
    themeBtn.innerHTML =
      '<span class="ukpc-icon-moon" aria-hidden="true">☾</span>' +
      '<span class="ukpc-icon-sun" aria-hidden="true">☀</span>' +
      '<span class="ukpc-sr-only ukpc-label-dark">Switch to dark theme</span>' +
      '<span class="ukpc-sr-only ukpc-label-light">Switch to light theme</span>';
    themeBtn.addEventListener("click", toggleTheme);

    actions.append(pinBtn, trayBtn, themeBtn);
    bar.append(brand, nav, actions);

    // Native <dialog> shortlist tray
    var dialog = document.createElement("dialog");
    dialog.id = "ukpc-tray-dialog";
    dialog.className = "ukpc-dialog";
    dialog.setAttribute("closedby", "any");
    dialog.setAttribute("aria-labelledby", "ukpc-tray-title");
    dialog.innerHTML =
      '<div class="ukpc-dialog-head">' +
      '<h1 id="ukpc-tray-title">Saved Postcode Shortlist</h1>' +
      '<button type="button" class="ukpc-pill-btn" id="ukpc-tray-close">Close</button>' +
      "</div>" +
      '<div class="ukpc-dialog-body" id="ukpc-tray-list"></div>' +
      '<div class="ukpc-dialog-foot">' +
      '<a class="ukpc-pill-btn" id="ukpc-compare-saved" href="compare.html">Compare Top 2</a>' +
      '<a class="ukpc-btn ukpc-btn-accent" href="dossier.html">Open Buyer Dossier (PDF)</a>' +
      "</div>";

    document.body.prepend(dialog);
    document.body.prepend(bar);

    installLightDismissFallback(dialog);
    dialog.addEventListener("close", function () { dialog.returnValue = ""; });
    document.getElementById("ukpc-tray-close").addEventListener("click", function () { dialog.close(); });

    refreshTrayUI();
  }

  function openTray() {
    var dialog = document.getElementById("ukpc-tray-dialog");
    if (dialog && !dialog.open) {
      refreshTrayUI();
      dialog.showModal();
    }
  }

  function wireCrossPageState() {
    var page = currentPage();
    var params = new URLSearchParams(window.location.search);
    var queryPc = normPostcode(params.get("postcode"));
    if (queryPc) setActivePostcode(queryPc);
    var state = loadSuiteState();
    var seedPc = queryPc || state.activePostcode;

    if (page === "index.html") {
      var idxInput = document.getElementById("postcodeInput");
      if (idxInput) {
        if (seedPc && !idxInput.value.trim()) idxInput.value = seedPc;
        idxInput.addEventListener("change", function () { setActivePostcode(idxInput.value); });
        idxInput.addEventListener("blur", function () { setActivePostcode(idxInput.value); });
      }
    } else if (page === "homefinder.html") {
      var hfInput = document.getElementById("postcode-input");
      if (hfInput) {
        if (seedPc && !hfInput.value.trim()) hfInput.value = seedPc;
        hfInput.addEventListener("change", function () { setActivePostcode(hfInput.value); });
        hfInput.addEventListener("blur", function () { setActivePostcode(hfInput.value); });
      }
    } else if (page === "ethnicity.html") {
      var ethInput = document.getElementById("postcodeInput");
      var ethBtn = document.getElementById("searchBtn");
      var statusEl = document.getElementById("status");
      if (ethInput) {
        if (seedPc && !ethInput.value.trim()) ethInput.value = seedPc;
        ethInput.addEventListener("change", function () { setActivePostcode(ethInput.value); });
        if (seedPc && ethBtn) {
          var tries = 0;
          var timer = window.setInterval(function () {
            tries += 1;
            var txt = statusEl ? statusEl.textContent : "";
            if ((txt && txt.indexOf("Loading") === -1) || tries > 20) {
              window.clearInterval(timer);
              if (txt && txt.indexOf("Loaded") !== -1) ethBtn.click();
            }
          }, 150);
        }
      }
    } else if (page === "compare.html") {
      var first = document.getElementById("first");
      var second = document.getElementById("second");
      if (first && second && !first.value.trim() && !second.value.trim() && state.saved.length >= 2) {
        first.value = normPostcode(state.saved[0].postcode);
        second.value = normPostcode(state.saved[1].postcode);
      } else if (first && !first.value.trim() && seedPc) {
        first.value = seedPc;
      }
    }
  }

  function init() {
    initThemeFromStorage();
    buildSuiteBar();
    wireCrossPageState();
    window.addEventListener("storage", function (e) {
      if (e.key === THEME_KEY) initThemeFromStorage();
      if (e.key === STATE_KEY) refreshTrayUI();
    });
  }

  // Expose tiny public API for dossier.html and tests
  window.ukpcSuite = {
    STATE_KEY: STATE_KEY,
    loadState: loadSuiteState,
    saveState: saveSuiteState,
    pinPostcode: pinPostcode,
    removePostcode: removePostcode,
    setActivePostcode: setActivePostcode,
    refreshTrayUI: refreshTrayUI,
  };

  initThemeFromStorage();
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();

/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Tech-Web MV3 Shell Bridge - Event-driven input focus & keyboard text helper */
(function () {
  if (window.__techWebContentLoaded) return;
  window.__techWebContentLoaded = true;

  const NON_TEXT_TYPES = {
    button: 1, submit: 1, reset: 1, checkbox: 1, radio: 1,
    file: 1, hidden: 1, image: 1, range: 1, color: 1
  };

  let lastFocusedEl = null;
  let lastStateKey = "";

  function deepActiveElement() {
    let el = document.activeElement;
    while (el && el.shadowRoot && el.shadowRoot.activeElement) {
      el = el.shadowRoot.activeElement;
    }
    return el;
  }

  function isEditable(el) {
    if (!el || !el.tagName) return false;
    const tag = el.tagName.toUpperCase();
    if (tag === "TEXTAREA") return !el.readOnly && !el.disabled;
    if (tag === "INPUT") {
      const tp = (el.type || "text").toLowerCase();
      return !NON_TEXT_TYPES[tp] && !el.readOnly && !el.disabled;
    }
    return !!el.isContentEditable;
  }

  function reportFocus() {
    const el = deepActiveElement();
    const ed = isEditable(el);
    if (ed) lastFocusedEl = el;
    const placeholder = ed ? String(el.placeholder || el.getAttribute("aria-label") || "").slice(0, 60) : "";
    const isPassword = ed && el.tagName.toUpperCase() === "INPUT" && (el.type || "").toLowerCase() === "password";
    const key = (ed ? "1" : "0") + "|" + placeholder + "|" + (isPassword ? "1" : "0");
    if (key === lastStateKey) return;
    lastStateKey = key;
    try {
      chrome.runtime.sendMessage({
        type: "focus",
        focused: ed,
        placeholder: placeholder,
        isPassword: isPassword
      }).catch(() => {});
    } catch (e) {
      // Extension context may be reloading
    }
  }

  window.addEventListener("focusin", () => setTimeout(reportFocus, 20), true);
  window.addEventListener("focusout", () => setTimeout(reportFocus, 60), true);
  window.addEventListener("click", () => setTimeout(reportFocus, 60), true);
  window.addEventListener("touchend", () => setTimeout(reportFocus, 80), true);

  // Keep MV3 service worker responsive while a tab is open (re-establishes on SW restart)
  (function keepAlivePort() {
    if (window !== window.top) return;
    try {
      const p = chrome.runtime.connect({ name: "techweb-keepalive" });
      p.onDisconnect.addListener(() => setTimeout(keepAlivePort, 1500));
    } catch (e) {
      setTimeout(keepAlivePort, 3000);
    }
  })();

  function setNativeValue(el, val) {
    const proto = el.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    const desc = Object.getOwnPropertyDescriptor(proto, "value");
    if (desc && typeof desc.set === "function") {
      desc.set.call(el, val);
    } else {
      el.value = val;
    }
  }

  function insertTextInto(el, text) {
    if (!el) return;
    try { el.focus(); } catch (e) {}
    const isInput = el.tagName === "INPUT" || el.tagName === "TEXTAREA";
    const before = isInput ? el.value : null;
    let inserted = false;
    try {
      inserted = document.execCommand("insertText", false, text);
    } catch (e) {
      inserted = false;
    }
    if (isInput && (!inserted || el.value === before)) {
      const start = typeof el.selectionStart === "number" ? el.selectionStart : el.value.length;
      const end = typeof el.selectionEnd === "number" ? el.selectionEnd : el.value.length;
      const next = el.value.slice(0, start) + text + el.value.slice(end);
      setNativeValue(el, next);
      try {
        el.setSelectionRange(start + text.length, start + text.length);
      } catch (e) {}
      try {
        el.dispatchEvent(new InputEvent("input", {
          bubbles: true,
          composed: true,
          data: text,
          inputType: "insertText"
        }));
      } catch (e) {
        el.dispatchEvent(new Event("input", { bubbles: true, composed: true }));
      }
      el.dispatchEvent(new Event("change", { bubbles: true, composed: true }));
    }
  }

  function sendEnterTo(el) {
    if (!el) return;
    try { el.focus(); } catch (e) {}
    const opts = { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true, cancelable: true, composed: true };
    el.dispatchEvent(new KeyboardEvent("keydown", opts));
    el.dispatchEvent(new KeyboardEvent("keypress", opts));
    el.dispatchEvent(new KeyboardEvent("keyup", opts));
    if (el.form && typeof el.form.requestSubmit === "function") {
      try { el.form.requestSubmit(); return; } catch (e) {}
    }
    if (el.form && typeof el.form.submit === "function") {
      try { el.form.submit(); return; } catch (e) {}
    }
    // Support Google Sign-In and SPA forms without native <form> submit
    const nextBtn = document.querySelector("#identifierNext button, #passwordNext button, button[type='submit']");
    if (nextBtn && typeof nextBtn.click === "function") {
      try { nextBtn.click(); } catch (e) {}
    }
  }

  function sendBackspaceTo(el) {
    if (!el) return;
    try { el.focus(); } catch (e) {}
    const isInput = el.tagName === "INPUT" || el.tagName === "TEXTAREA";
    const before = isInput ? el.value : null;
    let ok = false;
    try {
      ok = document.execCommand("delete", false, null);
    } catch (e) {
      ok = false;
    }
    if (isInput && (!ok || el.value === before)) {
      const start = typeof el.selectionStart === "number" ? el.selectionStart : el.value.length;
      const end = typeof el.selectionEnd === "number" ? el.selectionEnd : el.value.length;
      let next = el.value;
      let pos = start;
      if (end > start) {
        next = el.value.slice(0, start) + el.value.slice(end);
      } else if (start > 0) {
        next = el.value.slice(0, start - 1) + el.value.slice(start);
        pos = start - 1;
      }
      setNativeValue(el, next);
      try { el.setSelectionRange(pos, pos); } catch (e) {}
      try {
        el.dispatchEvent(new InputEvent("input", {
          bubbles: true,
          composed: true,
          inputType: "deleteContentBackward"
        }));
      } catch (e) {
        el.dispatchEvent(new Event("input", { bubbles: true, composed: true }));
      }
      el.dispatchEvent(new Event("change", { bubbles: true, composed: true }));
    }
  }

  function focusNextField(el) {
    const all = Array.prototype.slice.call(document.querySelectorAll("input, textarea, [contenteditable='true']"))
      .filter((x) => isEditable(x) && x.offsetParent !== null);
    if (!all.length) return;
    const idx = all.indexOf(el);
    const next = all[(idx + 1) % all.length];
    if (next) {
      next.focus();
      setTimeout(reportFocus, 20);
    }
  }

  function findOtpInput(preferred) {
    if (preferred && isEditable(preferred) && preferred.offsetParent !== null) {
      return preferred;
    }
    const selectors = [
      "input[autocomplete='one-time-code']",
      "input[name='totpPin']",
      "input[id='idvPin']",
      "input[id='totpPin']",
      "input[inputmode='numeric']",
      "input[type='tel']",
      "input[name*='otp' i]",
      "input[name*='code' i]",
      "input[name*='pin' i]",
      "input[id*='otp' i]",
      "input[id*='code' i]",
      "input[id*='pin' i]"
    ];
    for (let i = 0; i < selectors.length; i++) {
      const cand = document.querySelector(selectors[i]);
      if (cand && isEditable(cand) && cand.offsetParent !== null) {
        return cand;
      }
    }
    return preferred || null;
  }

  function fillOtpCode(code, preferred) {
    // 3rd defense-in-depth layer: strictly 4-8 ASCII digits only
    if (typeof code !== "string" || !/^[0-9]{4,8}$/.test(code)) return;
    const target = findOtpInput(preferred);
    if (!target) return;

    // Support split single-digit OTP boxes (e.g. 6 inputs with maxLength === 1)
    if (target.tagName === "INPUT" && target.maxLength === 1) {
      const boxes = Array.prototype.slice.call(document.querySelectorAll("input"))
        .filter((x) => isEditable(x) && x.offsetParent !== null && x.maxLength === 1);
      const startIdx = Math.max(0, boxes.indexOf(target));
      if (boxes.length - startIdx >= code.length) {
        for (let i = 0; i < code.length; i++) {
          const box = boxes[startIdx + i];
          box.focus();
          setNativeValue(box, code[i]);
          box.dispatchEvent(new Event("input", { bubbles: true, composed: true }));
          box.dispatchEvent(new Event("change", { bubbles: true, composed: true }));
        }
        return;
      }
    }

    // Standard single OTP input field (e.g. Google G-123456, banks, GitHub 2FA)
    target.focus();
    if (target.tagName === "INPUT" || target.tagName === "TEXTAREA") {
      setNativeValue(target, code);
      try { target.setSelectionRange(code.length, code.length); } catch (e) {}
      try {
        target.dispatchEvent(new InputEvent("input", {
          bubbles: true,
          composed: true,
          data: code,
          inputType: "insertFromPaste"
        }));
      } catch (e) {
        target.dispatchEvent(new Event("input", { bubbles: true, composed: true }));
      }
      target.dispatchEvent(new Event("change", { bubbles: true, composed: true }));
    } else {
      insertTextInto(target, code);
    }
  }

  chrome.runtime.onMessage.addListener((cmd) => {
    if (!cmd || !cmd.action) return;
    const active = deepActiveElement();
    const el = isEditable(active) ? active : (lastFocusedEl && lastFocusedEl.isConnected && isEditable(lastFocusedEl) ? lastFocusedEl : null);
    if (cmd.action === "otp") {
      fillOtpCode(String(cmd.code || ""), el);
      return;
    }
    if (!el) return;
    if (cmd.action === "text") {
      if (cmd.text) insertTextInto(el, cmd.text);
      if (cmd.enter) sendEnterTo(el);
    } else if (cmd.action === "key") {
      if (cmd.key === "Backspace") sendBackspaceTo(el);
      else if (cmd.key === "Enter") sendEnterTo(el);
      else if (cmd.key === "Tab") focusNextField(el);
    } else if (cmd.action === "blur") {
      if (typeof el.blur === "function") el.blur();
      lastFocusedEl = null;
      lastStateKey = "0||0";
    }
  });

  // Passive two-finger parallel horizontal swipe anywhere on page -> Back / Forward
  // Distinguishes parallel swipe from pinch-to-zoom and never interferes with 1-finger scrolling.
  if (window === window.top) {
    let g2 = null;
    let hudEl = null;

    function showSwipeHud(dir) {
      if (!hudEl) {
        hudEl = document.createElement("div");
        hudEl.style.cssText = [
          "position:fixed",
          "top:44%",
          "left:50%",
          "transform:translate(-50%,-50%)",
          "z-index:2147483647",
          "padding:10px 20px",
          "border-radius:999px",
          "background:rgba(14,28,51,0.92)",
          "border:1.5px solid #00e5ff",
          "color:#e8f6ff",
          "font:600 15px/1.2 -apple-system,BlinkMacSystemFont,sans-serif",
          "pointer-events:none",
          "box-shadow:0 6px 24px rgba(0,0,0,0.45)"
        ].join(";");
        (document.documentElement || document.body).appendChild(hudEl);
      }
      hudEl.textContent = dir === "back" ? "‹  Wstecz" : "Dalej  ›";
      hudEl.style.display = "block";
    }

    function hideSwipeHud() {
      if (hudEl) {
        hudEl.style.display = "none";
      }
    }

    window.addEventListener("touchstart", (e) => {
      if (e.touches && e.touches.length === 2) {
        const t0 = e.touches[0], t1 = e.touches[1];
        g2 = {
          x0: t0.clientX, y0: t0.clientY,
          x1: t1.clientX, y1: t1.clientY,
          d0: Math.hypot(t1.clientX - t0.clientX, t1.clientY - t0.clientY),
          dir: ""
        };
      } else {
        g2 = null;
        hideSwipeHud();
      }
    }, { capture: true, passive: true });

    window.addEventListener("touchmove", (e) => {
      if (!g2 || !e.touches || e.touches.length !== 2) return;
      const t0 = e.touches[0], t1 = e.touches[1];
      const dx0 = t0.clientX - g2.x0;
      const dy0 = t0.clientY - g2.y0;
      const dx1 = t1.clientX - g2.x1;
      const dy1 = t1.clientY - g2.y1;
      const avgDx = (dx0 + dx1) * 0.5;
      const avgDy = (dy0 + dy1) * 0.5;
      const d1 = Math.hypot(t1.clientX - t0.clientX, t1.clientY - t0.clientY);
      const distDelta = Math.abs(d1 - g2.d0);

      // Parallel check: both fingers move same horizontal direction, not pinching, horizontal dominates
      const sameDir = (dx0 > 18 && dx1 > 18) || (dx0 < -18 && dx1 < -18);
      const notPinch = distDelta < Math.max(42, Math.abs(avgDx) * 0.55);
      const horizontal = Math.abs(avgDx) > Math.abs(avgDy) * 1.45;

      if (sameDir && notPinch && horizontal && Math.abs(avgDx) >= 52) {
        g2.dir = avgDx > 0 ? "back" : "forward";
        showSwipeHud(g2.dir);
      } else {
        g2.dir = "";
        hideSwipeHud();
      }
    }, { capture: true, passive: true });

    const finishTwoFinger = () => {
      if (g2 && g2.dir) {
        const dir = g2.dir;
        g2 = null;
        hideSwipeHud();
        try {
          chrome.runtime.sendMessage({ type: "nav", dir });
        } catch (e) {
          if (dir === "back") history.back();
          else history.forward();
        }
      } else {
        g2 = null;
        hideSwipeHud();
      }
    };

    window.addEventListener("touchend", finishTwoFinger, { capture: true, passive: true });
    window.addEventListener("touchcancel", () => {
      g2 = null;
      hideSwipeHud();
    }, { capture: true, passive: true });

    // Unblock aggressive Reddit "Get the Reddit app to keep exploring" modal overlays
    // (including nested Shadow DOM bottom sheets and scroll locks)
    if (location.hostname === "reddit.com" || location.hostname.endsWith(".reddit.com")) {
      const unblockReddit = () => {
        try {
          const walk = (root, depth) => {
            if (!root || depth > 5) return;
            const els = root.querySelectorAll ? root.querySelectorAll("*") : [];
            for (let i = 0; i < els.length; i++) {
              const el = els[i];
              const tag = (el.tagName || "").toLowerCase();
              if (
                tag.includes("xpromo") ||
                tag === "rpl-modal-card" ||
                (tag === "faceplate-bottom-sheet" && el.hasAttribute("open"))
              ) {
                const txt = (el.textContent || "").toLowerCase();
                if (
                  tag.includes("xpromo") ||
                  txt.includes("get the reddit app") ||
                  txt.includes("open in app") ||
                  txt.includes("otwórz aplikację") ||
                  txt.includes("pobierz aplikację") ||
                  txt.includes("keep exploring")
                ) {
                  // Prefer clicking Continue/Close if present, otherwise hide overlay cleanly
                  const btns = (el.shadowRoot || el).querySelectorAll("button, a");
                  for (let j = 0; j < btns.length; j++) {
                    const bt = (btns[j].textContent || "").trim().toLowerCase();
                    if (bt.includes("continue") || bt.includes("kontynuuj") || bt === "not now" || bt === "close") {
                      try { btns[j].click(); } catch (e) {}
                    }
                  }
                  el.style.setProperty("display", "none", "important");
                  el.style.setProperty("pointer-events", "none", "important");
                  if (el.hasAttribute("open")) el.removeAttribute("open");
                }
              }
              if (el.shadowRoot) walk(el.shadowRoot, depth + 1);
            }
          };
          walk(document, 0);
          if (document.documentElement) {
            document.documentElement.style.overflow = "auto";
            document.documentElement.style.position = "static";
          }
          if (document.body) {
            document.body.style.overflow = "auto";
            document.body.style.position = "static";
            document.body.classList.remove("scroll-disabled", "overflow-hidden");
          }
        } catch (e) {}
      };
      const startRedditGuard = () => {
        unblockReddit();
        setTimeout(unblockReddit, 500);
        setTimeout(unblockReddit, 1500);
        setTimeout(unblockReddit, 3200);
        if (document.body) {
          const mo = new MutationObserver(() => unblockReddit());
          mo.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["open", "style", "class"] });
        }
      };
      if (document.readyState === "loading") {
        window.addEventListener("DOMContentLoaded", startRedditGuard, { once: true });
      } else {
        startRedditGuard();
      }
    }
  }

  // Reliable Ad Close ("✕" / "Zamknij") handler across both top-level DOM and cross-origin ad iframes.
  // Ensures tapping an ad's close button genuinely closes the ad container instead of failing or
  // hijacking the tap into an advertiser redirect, without affecting regular site dialogs.
  (() => {
    const CLOSE_TEXT_RE = /^(x|×|✕|✖|╳|✕\s*zamknij|zamknij(\s+reklam[eę])?|close(\s+ad)?|skip(\s+ad)?|pomi[nń](\s+reklam[eę])?|ukryj)$/i;
    const CLOSE_ATTR_RE = /(close|dismiss|zamknij|pomin|skip|hide[-_]?ad|ad[-_]?close|btn[-_]?close|ic[-_]?close)/i;
    const AD_BOX_RE = /(^|[-_\s])(ad|ads|adv|advert|advertising|reklam[a-z]*|banner|billboard|interstitial|vignette|sticky[-_]?ad|outstream|adslot|adbox|adwrap|adcontainer|adunit|adsbygoogle|dfp|gpt[-_]?ad|onet[-_]?ad|inpl[-_]?ad|int[-_]?ad|wp[-_]?ad|promo[-_]?box|autopromocja|sponsored|taboola|outbrain|criteo|mgid|teads|optad)([-_\s]|$)/i;
    const AD_LABEL_RE = /\b(reklama|autopromocja|materiał promocyjny|material promocyjny|sponsored|advertisement)\b/i;

    function getElMeta(el) {
      if (!el || el.nodeType !== 1) return "";
      const cls = typeof el.className === "string" ? el.className : (el.getAttribute("class") || "");
      return [
        el.id || "",
        cls,
        el.getAttribute("aria-label") || "",
        el.getAttribute("title") || "",
        el.getAttribute("data-testid") || "",
        el.getAttribute("data-ad") || "",
        el.getAttribute("data-slot") || "",
        el.getAttribute("name") || ""
      ].join(" ");
    }

    function findCloseTrigger(startEl) {
      let el = startEl;
      for (let i = 0; i < 4 && el && el.nodeType === 1; i++) {
        const tag = (el.tagName || "").toUpperCase();
        if (tag === "HTML" || tag === "BODY") break;
        const txt = (el.textContent || "").trim();
        const meta = getElMeta(el);
        const rect = el.getBoundingClientRect ? el.getBoundingClientRect() : null;
        const smallEnough = !rect || (rect.width <= 160 && rect.height <= 90);
        if (smallEnough && ((txt.length > 0 && txt.length <= 22 && CLOSE_TEXT_RE.test(txt)) || CLOSE_ATTR_RE.test(meta))) {
          return el;
        }
        el = el.parentElement;
      }
      return null;
    }

    function isLikelyAdBox(el) {
      if (!el || el.nodeType !== 1) return false;
      const tag = (el.tagName || "").toUpperCase();
      if (tag === "HTML" || tag === "BODY" || tag === "MAIN" || tag === "ARTICLE" || tag === "HEADER" || tag === "NAV") {
        return false;
      }
      const meta = getElMeta(el);
      if (AD_BOX_RE.test(meta)) return true;
      if (tag === "INS" && /adsbygoogle/i.test(meta)) return true;
      try {
        const cs = window.getComputedStyle(el);
        const isFloating = cs.position === "fixed" || cs.position === "sticky" || (cs.position === "absolute" && parseInt(cs.zIndex || "0", 10) >= 50);
        if (isFloating) {
          const rect = el.getBoundingClientRect();
          if (rect.width >= 180 && rect.height >= 40) {
            const snippet = (el.innerText || "").slice(0, 400);
            if (AD_LABEL_RE.test(snippet)) return true;
            if (el.querySelector && el.querySelector("iframe, ins.adsbygoogle")) {
              // Avoid false positives on main app wrappers
              if (rect.height <= window.innerHeight * 0.96) return true;
            }
          }
        }
      } catch (e) {}
      return false;
    }

    function findEnclosingAdBox(triggerEl) {
      let cur = triggerEl ? triggerEl.parentElement : null;
      let best = null;
      for (let depth = 0; depth < 9 && cur && cur.nodeType === 1; depth++) {
        const tag = (cur.tagName || "").toUpperCase();
        if (tag === "HTML" || tag === "BODY") break;
        if (isLikelyAdBox(cur)) {
          best = cur;
        }
        cur = cur.parentElement;
      }
      return best;
    }

    function collapseAdElement(box) {
      if (!box || !box.style) return;
      box.style.setProperty("display", "none", "important");
      box.style.setProperty("visibility", "hidden", "important");
      box.style.setProperty("height", "0px", "important");
      box.style.setProperty("min-height", "0px", "important");
      box.style.setProperty("max-height", "0px", "important");
      box.style.setProperty("pointer-events", "none", "important");
      try {
        if (document.documentElement) document.documentElement.style.overflow = "auto";
        if (document.body) {
          document.body.style.overflow = "auto";
          document.body.style.position = "static";
        }
      } catch (e) {}
    }

    // Top-level listener: collapse any ad iframe whose internal "✕" button was tapped
    if (window === window.top) {
      window.addEventListener("message", (ev) => {
        if (!ev || !ev.data || ev.data.__techwebCloseAdFrame !== true) return;
        const frames = document.querySelectorAll("iframe");
        for (let i = 0; i < frames.length; i++) {
          if (frames[i].contentWindow === ev.source) {
            const box = findEnclosingAdBox(frames[i]) || frames[i];
            collapseAdElement(box);
            break;
          }
        }
      });
    }

    function handleAdCloseEvent(e) {
      const target = e.target;
      const trigger = findCloseTrigger(target);
      if (!trigger) return;

      if (window !== window.top) {
        // Inside an iframe: if it looks like an ad frame, collapse locally AND ask top window to collapse the iframe
        const locMeta = (location.hostname + " " + location.pathname + " " + (document.title || "")).toLowerCase();
        const inAdFrame = AD_BOX_RE.test(locMeta) || AD_LABEL_RE.test((document.body && document.body.innerText || "").slice(0, 300)) || (window.innerHeight < 750 && !!findEnclosingAdBox(trigger));
        if (inAdFrame) {
          e.preventDefault();
          e.stopImmediatePropagation();
          try { window.top.postMessage({ __techwebCloseAdFrame: true }, "*"); } catch (err) {}
          const localBox = findEnclosingAdBox(trigger);
          if (localBox) collapseAdElement(localBox);
        }
        return;
      }

      const adBox = findEnclosingAdBox(trigger);
      if (!adBox) return;

      // Prevent fake "✕" links from redirecting into advertiser pages
      const wrappingLink = trigger.closest ? trigger.closest("a[href]") : null;
      if (wrappingLink) {
        e.preventDefault();
        e.stopImmediatePropagation();
      }
      collapseAdElement(adBox);
    }

    document.addEventListener("click", handleAdCloseEvent, true);
    document.addEventListener("touchend", handleAdCloseEvent, { capture: true, passive: false });
  })();

  // Isolated-world relay for Sailfish OS Geolocation & Motion/Orientation sensors
  // (Uses window.postMessage for cross-world structured clone and independently verifies Permissions API)
  (function initSailfishSensorRelay() {
    function reply(id, payload) {
      window.postMessage({ __twSensorRes: true, id: id, payload: payload || { ok: false } }, "*");
    }

    window.addEventListener("message", async (ev) => {
      if (ev.source !== window) return;
      const d = ev.data;
      if (!d || d.__twSensorReq !== true || typeof d.id !== "number" || !d.kind) return;

      if (d.kind === "location") {
        if (!window.isSecureContext) {
          reply(d.id, { ok: false, code: 1, message: "Only secure origins are allowed" });
          return;
        }
        try {
          if (navigator.permissions && navigator.permissions.query) {
            const st = await navigator.permissions.query({ name: "geolocation" });
            if (!st || st.state !== "granted") {
              reply(d.id, { ok: false, code: 1, message: "User denied Geolocation" });
              return;
            }
          } else {
            reply(d.id, { ok: false, code: 1, message: "Permissions API unavailable" });
            return;
          }
        } catch (e) {
          reply(d.id, { ok: false, code: 1, message: "Permission check failed" });
          return;
        }
      }

      try {
        chrome.runtime.sendMessage(
          { type: "sensor", kind: String(d.kind), params: d.params || {} },
          (resp) => {
            if (chrome.runtime.lastError) {
              reply(d.id, { ok: false, code: 2, message: "Bridge unavailable" });
            } else {
              reply(d.id, resp || { ok: false });
            }
          }
        );
      } catch (e) {
        reply(d.id, { ok: false, code: 2, message: "Extension context error" });
      }
    });
  })();
})();

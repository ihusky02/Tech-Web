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
    el.focus();
    let inserted = false;
    try {
      inserted = document.execCommand("insertText", false, text);
    } catch (e) {
      inserted = false;
    }
    if (!inserted && (el.tagName === "INPUT" || el.tagName === "TEXTAREA")) {
      const start = typeof el.selectionStart === "number" ? el.selectionStart : el.value.length;
      const end = typeof el.selectionEnd === "number" ? el.selectionEnd : el.value.length;
      const next = el.value.slice(0, start) + text + el.value.slice(end);
      setNativeValue(el, next);
      try {
        el.setSelectionRange(start + text.length, start + text.length);
      } catch (e) {}
      el.dispatchEvent(new Event("input", { bubbles: true, composed: true }));
      el.dispatchEvent(new Event("change", { bubbles: true, composed: true }));
    }
  }

  function sendEnterTo(el) {
    if (!el) return;
    const opts = { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true, cancelable: true, composed: true };
    el.dispatchEvent(new KeyboardEvent("keydown", opts));
    el.dispatchEvent(new KeyboardEvent("keypress", opts));
    el.dispatchEvent(new KeyboardEvent("keyup", opts));
    if (el.form && typeof el.form.requestSubmit === "function") {
      try { el.form.requestSubmit(); } catch (e) {
        try { el.form.submit(); } catch (e2) {}
      }
    } else if (el.form && typeof el.form.submit === "function") {
      try { el.form.submit(); } catch (e) {}
    }
  }

  function sendBackspaceTo(el) {
    if (!el) return;
    el.focus();
    let ok = false;
    try {
      ok = document.execCommand("delete", false, null);
    } catch (e) {
      ok = false;
    }
    if (!ok && (el.tagName === "INPUT" || el.tagName === "TEXTAREA")) {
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
      el.dispatchEvent(new Event("input", { bubbles: true, composed: true }));
    }
  }

  chrome.runtime.onMessage.addListener((cmd) => {
    if (!cmd || !cmd.action) return;
    const el = isEditable(deepActiveElement()) ? deepActiveElement() : (isEditable(lastFocusedEl) ? lastFocusedEl : null);
    if (cmd.action === "text") {
      if (cmd.text) insertTextInto(el, cmd.text);
      if (cmd.enter) sendEnterTo(el);
    } else if (cmd.action === "key") {
      if (cmd.key === "Backspace") sendBackspaceTo(el);
      else if (cmd.key === "Enter") sendEnterTo(el);
    } else if (cmd.action === "blur") {
      if (el && typeof el.blur === "function") el.blur();
      lastFocusedEl = null;
      lastStateKey = "0||0";
    }
  });
})();

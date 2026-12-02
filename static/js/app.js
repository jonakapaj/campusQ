// Progressive enhancement only: every page works without this file.
// <select data-autosubmit> submits its form as soon as the value changes.
document.addEventListener("change", (event) => {
  const target = event.target;
  if (target instanceof HTMLSelectElement && target.dataset.autosubmit !== undefined) {
    target.form?.requestSubmit();
  }
});

// <form data-confirm="Question?"> asks before submitting. Without JS it just submits.
document.addEventListener("submit", (event) => {
  const form = event.target;
  if (form instanceof HTMLFormElement && form.dataset.confirm && !window.confirm(form.dataset.confirm)) {
    event.preventDefault();
  }
});

// Installable app (PWA). The worker caches static files only, never pages.
if ("serviceWorker" in navigator && document.body.dataset.serviceWorker !== undefined) {
  window.addEventListener("load", () => navigator.serviceWorker.register("/sw.js"));
}

// Poll the notification badge only while the tab is visible (no eval: CSP-safe).
document.addEventListener("htmx:beforeRequest", (event) => {
  if (document.hidden && event.detail.elt.id === "unread-badge") event.preventDefault();
});

// ---------------------------------------------------------------------------
// Forms: busy state, no double submits, inline validation, counters, files.
// Messages come translated from data-msg-* on <body>.
const msg = (key) => document.body.dataset[`msg${key}`] || "";

function setBusy(button, busy) {
  if (!button) return;
  button.toggleAttribute("aria-busy", busy);
  if (busy) button.setAttribute("aria-busy", "true");
  button.disabled = busy;
}

document.addEventListener("submit", (event) => {
  const form = event.target;
  if (!(form instanceof HTMLFormElement) || event.defaultPrevented) return;
  if (form.method.toLowerCase() === "get" || form.hasAttribute("hx-post")) return;
  if (!validateForm(form)) {
    event.preventDefault();
    return;
  }
  if (form.dataset.submitting) {
    event.preventDefault(); // a second click while the first is on its way
    return;
  }
  form.dataset.submitting = "1";
  // After this tick, so the clicked button's name/value is still submitted.
  setTimeout(() => setBusy(event.submitter || form.querySelector("[type=submit]"), true));
});

// Back/forward cache: a restored page must not keep a frozen busy button.
window.addEventListener("pageshow", () => {
  document.querySelectorAll("form[data-submitting]").forEach((form) => {
    delete form.dataset.submitting;
    form.querySelectorAll("[aria-busy]").forEach((b) => setBusy(b, false));
  });
});

function showFieldError(field, text) {
  const box = document.getElementById(`${field.id}_error`);
  if (!box) return;
  field.setAttribute("aria-invalid", text ? "true" : "false");
  if (text) {
    box.textContent = text;
    box.hidden = false;
    const describedBy = new Set((field.getAttribute("aria-describedby") || "").split(" ").filter(Boolean));
    describedBy.add(box.id);
    field.setAttribute("aria-describedby", [...describedBy].join(" "));
  } else if (box.dataset.client) {
    box.textContent = "";
    box.hidden = true;
  }
  box.dataset.client = text ? "1" : "";
}

function checkField(field) {
  if (!(field instanceof HTMLInputElement || field instanceof HTMLTextAreaElement || field instanceof HTMLSelectElement)) return true;
  if (field.type === "file") return checkFiles(field);
  let text = "";
  if (field.required && !field.value.trim()) text = msg("Required");
  else if (field.maxLength > 0 && field.value.length > field.maxLength) text = msg("TooLong");
  showFieldError(field, text);
  return !text;
}

function checkFiles(input) {
  const files = [...(input.files || [])];
  const max = Number(input.dataset.maxFiles || (input.multiple ? 4 : 1));
  let text = "";
  if (files.length > max) text = msg("TooManyFiles");
  else if (files.some((f) => f.size > 5 * 1024 * 1024)) text = msg("FileTooBig");
  else if (files.some((f) => !["image/jpeg", "image/png", "image/webp"].includes(f.type))) text = msg("FileType");
  showFieldError(input, text);
  return !text;
}

function validateForm(form) {
  let firstBad = null;
  form.querySelectorAll("input, textarea, select").forEach((field) => {
    if (!checkField(field) && !firstBad) firstBad = field;
  });
  firstBad?.focus();
  return !firstBad;
}

document.addEventListener("focusout", (event) => {
  if (event.target.closest?.("form.form")) checkField(event.target);
});
document.addEventListener("change", (event) => {
  if (event.target instanceof HTMLInputElement && event.target.type === "file") checkFiles(event.target);
});

// Live "123 / 500" counters under text areas with a maxlength.
function attachCounter(area) {
  if (area.dataset.counter) return;
  area.dataset.counter = "1";
  const counter = document.createElement("p");
  counter.className = "mt-1 text-right text-xs muted";
  counter.setAttribute("aria-live", "polite");
  const update = () => {
    counter.textContent = `${area.value.length} / ${area.maxLength}`;
  };
  area.addEventListener("input", update);
  area.after(counter);
  update();
}
const counters = () => document.querySelectorAll("textarea[maxlength]").forEach(attachCounter);
document.addEventListener("DOMContentLoaded", counters);
document.addEventListener("htmx:afterSettle", counters);

// The first field with a server error gets the focus (screen readers announce it).
document.addEventListener("DOMContentLoaded", () => {
  const invalid = document.querySelector('form.form [aria-invalid="true"]');
  if (invalid) invalid.focus();
});

// ---------------------------------------------------------------------------
// Instant like / vote / follow: update now, the server's answer replaces it,
// and an error rolls it back with a message.
function toast(text) {
  const region = document.getElementById("toasts");
  if (!region) return;
  const item = document.createElement("p");
  item.className = "alert-error pointer-events-auto shadow-lg";
  item.textContent = text;
  region.append(item);
  setTimeout(() => item.remove(), 5000);
}

document.addEventListener("htmx:beforeRequest", (event) => {
  const form = event.detail.elt;
  if (!(form instanceof HTMLFormElement) || form.dataset.optimistic === undefined) return;
  const target = form.closest("[data-optimistic-root]");
  if (!target) return;
  form.dataset.snapshot = target.innerHTML;
  const button = form.querySelector("button[aria-pressed]");
  const count = target.querySelector("[data-count]");
  if (button) {
    const pressed = button.getAttribute("aria-pressed") !== "true";
    target.querySelectorAll("button[aria-pressed]").forEach((b) => b.setAttribute("aria-pressed", "false"));
    button.setAttribute("aria-pressed", String(pressed));
    button.classList.toggle("text-accent", pressed);
    if (count) {
      const delta = Number(form.dataset.optimistic || 1) * (pressed ? 1 : -1);
      const previous = Number(target.dataset.myVote || 0);
      const vote = pressed ? Number(form.dataset.optimistic || 1) : 0;
      count.textContent = String(
        Number(count.textContent) + (target.dataset.myVote !== undefined ? vote - previous : delta)
      );
    }
    const label = button.querySelector("[data-label-on]");
    if (label) label.textContent = pressed ? label.dataset.labelOn : label.dataset.labelOff;
  }
});

document.addEventListener("htmx:afterRequest", (event) => {
  const form = event.detail.elt;
  if (!(form instanceof HTMLFormElement) || form.dataset.optimistic === undefined) return;
  if (event.detail.successful) return;
  const target = form.closest("[data-optimistic-root]");
  if (target && form.dataset.snapshot !== undefined) {
    target.innerHTML = form.dataset.snapshot;
    htmx.process(target);
  }
  toast(msg("Network"));
});

// HTMX forms (comments, likes, follows) get the busy state too.
document.addEventListener("htmx:beforeRequest", (event) => {
  const form = event.detail.elt;
  if (form instanceof HTMLFormElement && form.dataset.optimistic === undefined) {
    setBusy(form.querySelector("[type=submit]"), true);
  }
});
document.addEventListener("htmx:afterRequest", (event) => {
  const form = event.detail.elt;
  if (form instanceof HTMLFormElement) setBusy(form.querySelector("[type=submit]"), false);
  if (!event.detail.successful && form instanceof HTMLFormElement && form.dataset.optimistic === undefined) {
    toast(msg("Network"));
  }
});

// The Tangle website text editor. Loaded only by edit.sh (tools/cms.py --edit), never on the live site.
(function () {
  "use strict";
  const CMS = window.__CMS;
  const ONE_LINE = new Set(["H1", "H2", "H3", "H4", "H5", "H6", "LI", "A", "BUTTON", "SPAN", "SMALL", "I", "B", "EM", "STRONG", "FIGCAPTION", "DT", "SUMMARY", "LABEL", "TITLE"]);
  const dirty = new Set();
  let titleDirty = false;
  let busy = false;

  function $(tag, props, ...kids) {
    const el = document.createElement(tag);
    Object.assign(el, props || {});
    kids.forEach(k => el.append(k));
    return el;
  }

  async function post(url, data) {
    const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
    return r.json();
  }

  // ------------------------------------------------------------------ toolbar
  const bar = $("div", { className: "cms-bar", role: "toolbar", ariaLabel: "Website editor" });
  const pageSel = $("select", { className: "cms-page", title: "Page to edit" });
  const label = p => p === "index.html" ? "Home" : p.replace(/\.html$/, "").replace(/^./, c => c.toUpperCase());
  CMS.pages.forEach(p => pageSel.append($("option", { value: p, textContent: label(p), selected: p === CMS.page })));
  const titleIn = $("input", { className: "cms-title", value: document.title, title: "The page title shown in the browser tab and in search results", placeholder: "Page title" });
  const state = $("span", { className: "cms-state" });
  const saveBtn = $("button", { className: "cms-btn cms-primary", textContent: "Save", title: "Save your changes to this page (Ctrl+S or Cmd+S)" });
  const discardBtn = $("button", { className: "cms-btn", textContent: "Discard", title: "Throw away unsaved changes on this page" });
  const msgIn = $("input", { className: "cms-msg", placeholder: "What did you change?", title: "A short note for the history of the site" });
  const pushBtn = $("button", { className: "cms-btn cms-push", textContent: "Commit & push", title: "Record the saved changes in git and send them to GitHub" });
  const git = $("span", { className: "cms-git" });
  bar.append(
    $("span", { className: "cms-logo", textContent: "Editing" }), pageSel, titleIn,
    $("span", { className: "cms-sep" }), state, saveBtn, discardBtn,
    $("span", { className: "cms-sep" }), msgIn, pushBtn, git
  );
  const toast = $("div", { className: "cms-toast", role: "status" });
  const logBox = $("pre", { className: "cms-log" });
  logBox.addEventListener("click", () => logBox.classList.remove("show"));

  function say(text, kind) {
    toast.textContent = text;
    toast.className = "cms-toast show " + (kind || "");
    clearTimeout(say.t);
    say.t = setTimeout(() => toast.classList.remove("show"), kind === "bad" ? 9000 : 3500);
  }

  function count() { return dirty.size + (titleDirty ? 1 : 0); }

  function refresh() {
    const n = count();
    state.textContent = n ? `${n} unsaved change${n > 1 ? "s" : ""}` : "All changes saved";
    state.classList.toggle("cms-unsaved", n > 0);
    saveBtn.disabled = busy || n === 0;
    discardBtn.disabled = busy || n === 0;
    pushBtn.disabled = busy || n > 0;
    pushBtn.title = n > 0 ? "Save first, then commit and push" : "Record the saved changes in git and send them to GitHub";
  }

  async function refreshGit() {
    try {
      const s = await (await fetch("/__cms/status")).json();
      if (!s.ok) { git.textContent = s.error; return; }
      const n = s.changed.length, c = s.unpushed;
      const parts = [];
      if (n) parts.push(`${n} file${n > 1 ? "s" : ""} changed`);
      if (c) parts.push(`${c} commit${c > 1 ? "s" : ""} not pushed`);
      if (c === null && !n) parts.push("not on GitHub yet");
      git.textContent = `${parts.length ? parts.join(", ") : "Up to date with GitHub"} · ${s.branch}`;
      git.title = s.changed.join("\n");
    } catch (e) { git.textContent = ""; }
  }

  // ------------------------------------------------------------------ editing
  function cleanHTML(el) {
    const copy = el.cloneNode(true);
    // Browsers sometimes wrap new lines in <div> or <p>: keep the text, use line breaks.
    copy.querySelectorAll("div, p").forEach(b => {
      const frag = document.createDocumentFragment();
      if (b.previousSibling) frag.append(document.createElement("br"));
      while (b.firstChild) frag.append(b.firstChild);
      b.replaceWith(frag);
    });
    copy.querySelectorAll("[style]").forEach(n => n.removeAttribute("style"));
    copy.querySelectorAll("[contenteditable]").forEach(n => n.removeAttribute("contenteditable"));
    copy.querySelectorAll("font").forEach(f => f.replaceWith(...f.childNodes));
    return copy.innerHTML.replace(/&nbsp;/g, " ");
  }

  document.querySelectorAll("[data-cms]").forEach(el => {
    el.contentEditable = "true";
    el.spellcheck = true;
    el.addEventListener("input", () => { dirty.add(el); el.classList.add("cms-dirty"); refresh(); });
    el.addEventListener("keydown", e => {
      if (e.key !== "Enter") return;
      e.preventDefault();
      if (ONE_LINE.has(el.tagName)) return;
      document.execCommand(el.tagName === "PRE" ? "insertText" : "insertLineBreak", false, "\n");
    });
    el.addEventListener("paste", e => {
      e.preventDefault();
      let text = (e.clipboardData || window.clipboardData).getData("text/plain");
      if (ONE_LINE.has(el.tagName)) text = text.replace(/\s*\n\s*/g, " ");
      document.execCommand("insertText", false, text);
    });
  });

  titleIn.addEventListener("input", () => { titleDirty = titleIn.value !== document.title; refresh(); });

  // Links don't navigate while editing (you click them to edit their text). Ctrl/Cmd+click follows one.
  document.addEventListener("click", e => {
    const a = e.target.closest("a[href]");
    if (!a || bar.contains(a)) return;
    e.preventDefault();
    if (!(e.metaKey || e.ctrlKey)) return;
    const url = new URL(a.href, location.href);
    if (url.origin === location.origin) go(url.pathname.slice(1) + url.hash);
    else window.open(url.href, "_blank", "noopener");
  }, true);

  function go(target) {
    if (count() && !confirm("You have unsaved changes on this page. Leave without saving them?")) {
      pageSel.value = CMS.page;
      return;
    }
    dirty.clear(); titleDirty = false;
    location.href = "/" + target;
  }
  pageSel.addEventListener("change", () => go(pageSel.value));

  async function save() {
    if (!count() || busy) return;
    const changes = {};
    for (const el of dirty) {
      if (!el.textContent.trim()) {
        el.focus();
        say("A piece of text can't be left empty. Type something, or click Discard.", "bad");
        return;
      }
      changes[el.dataset.cms] = cleanHTML(el);
    }
    busy = true; refresh(); state.textContent = "Saving…";
    try {
      const r = await post("/__cms/save", { page: CMS.page, hash: CMS.hash, changes, title: titleDirty ? titleIn.value : null });
      if (!r.ok) { say(r.error, "bad"); busy = false; refresh(); return; }
      const also = r.also && r.also.length ? ` (and the same text on ${r.also.join(", ")})` : "";
      sessionStorage.setItem("cms-after-reload", JSON.stringify({ y: scrollY, msg: "Saved" + also }));
      dirty.clear(); titleDirty = false;
      location.reload();
    } catch (e) {
      say("Couldn't reach the editor. Is edit.sh still running?", "bad");
      busy = false; refresh();
    }
  }
  saveBtn.addEventListener("click", save);
  document.addEventListener("keydown", e => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") { e.preventDefault(); save(); }
  });

  discardBtn.addEventListener("click", () => {
    if (!confirm("Throw away the unsaved changes on this page?")) return;
    dirty.clear(); titleDirty = false;
    sessionStorage.setItem("cms-after-reload", JSON.stringify({ y: scrollY, msg: "Changes discarded" }));
    location.reload();
  });

  pushBtn.addEventListener("click", async () => {
    busy = true; refresh(); pushBtn.textContent = "Pushing…";
    try {
      const r = await post("/__cms/publish", { message: msgIn.value });
      logBox.textContent = (r.log || "") + "\n\n(click to close)";
      if (r.ok) { say("Committed and pushed to GitHub"); msgIn.value = ""; }
      else { say(r.error + " Details below.", "bad"); logBox.classList.add("show"); }
    } catch (e) {
      say("Couldn't reach the editor. Is edit.sh still running?", "bad");
    }
    busy = false; pushBtn.textContent = "Commit & push"; refresh(); refreshGit();
  });

  window.addEventListener("beforeunload", e => { if (count()) { e.preventDefault(); e.returnValue = ""; } });

  // This script is deferred, so the page is already parsed here.
  (function init() {
    document.body.classList.add("cms-on");
    document.body.append(bar, toast, logBox);
    refresh(); refreshGit();
    const after = sessionStorage.getItem("cms-after-reload");
    if (after) {
      sessionStorage.removeItem("cms-after-reload");
      const a = JSON.parse(after);
      window.scrollTo(0, a.y || 0);
      say(a.msg);
    }
  })();
})();

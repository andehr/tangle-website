"""Local preview server and text editor for the Tangle website.

    python3 tools/cms.py            serve the site for previewing (run.sh)
    python3 tools/cms.py --edit     serve it with the text editor switched on (edit.sh)

Standard library only, listening on this computer alone (127.0.0.1).

How editing works: when a page is served in edit mode, each outermost element that holds
text of its own and no block-level children (a heading, a paragraph, a list item, a
link...) gets a ``data-cms`` number. The browser sends back the new inner HTML of the elements you
changed, by number, and the server writes it into the same places in the file, so
everything else in the file stays exactly as it was. Elements inside a region marked
``data-shared="nav"`` (or any other name) are the same on every page: an edit there is
copied to the matching element on every other page that still has the old text.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import http.server
import json
import os
import socket
import subprocess
import sys
import threading
import urllib.parse
import webbrowser
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = Path(__file__).resolve().parent

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
# Elements whose contents are never text you edit on the page.
SKIP = {"head", "script", "style", "svg", "noscript", "template", "video", "audio", "canvas", "iframe", "select", "textarea"}
# Block-level elements: an editable element may not contain any of these.
BLOCK = {
    "address", "article", "aside", "blockquote", "details", "div", "dl", "dt", "dd", "fieldset",
    "figcaption", "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr",
    "li", "main", "nav", "ol", "p", "pre", "section", "table", "thead", "tbody", "tr", "td", "th",
    "ul", "summary", "body", "html",
}


class Element:
    __slots__ = ("tag", "start", "open_end", "close_start", "parent", "text", "direct", "block_inside", "skip", "shared")

    def __init__(self, tag, start, open_end, parent, skip, shared):
        self.tag = tag
        self.start = start            # offset of "<tag"
        self.open_end = open_end      # offset just after the start tag's ">"
        self.close_start = None       # offset of "</tag>"
        self.parent = parent
        self.text = False             # any non-blank text inside
        self.direct = False           # non-blank text directly inside, not only in children
        self.block_inside = False     # any block-level element inside
        self.skip = skip
        self.shared = shared          # name of the data-shared region it sits in


class Scanner(HTMLParser):
    """Finds every element with its exact offsets in the source."""

    def __init__(self, source: str):
        super().__init__(convert_charrefs=True)
        self.source = source
        self.line_starts = [0]
        for i, ch in enumerate(source):
            if ch == "\n":
                self.line_starts.append(i + 1)
        self.elements: list[Element] = []
        self.stack: list[Element] = []
        self.title: tuple[int, int] | None = None
        self.feed(source)
        self.close()

    def here(self) -> int:
        line, col = self.getpos()
        return self.line_starts[line - 1] + col

    def handle_starttag(self, tag, attrs):
        start = self.here()
        raw = self.get_starttag_text() or ""
        parent = self.stack[-1] if self.stack else None
        if tag in BLOCK:
            for p in self.stack:
                p.block_inside = True
        if tag in VOID:
            return
        skip = tag in SKIP or (parent is not None and parent.skip)
        shared = dict(attrs).get("data-shared") or (parent.shared if parent else None)
        el = Element(tag, start, start + len(raw), parent, skip, shared)
        self.elements.append(el)
        self.stack.append(el)

    def handle_startendtag(self, tag, attrs):
        if tag in BLOCK:
            for p in self.stack:
                p.block_inside = True

    def handle_endtag(self, tag):
        pos = self.here()
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i].tag == tag:
                for el in self.stack[i:]:
                    el.close_start = pos if el is self.stack[i] else el.close_start
                if tag == "title":
                    self.title = (self.stack[i].open_end, pos)
                del self.stack[i:]
                return

    def handle_data(self, data):
        if data.strip() and not (self.stack and self.stack[-1].skip):
            for el in self.stack:
                el.text = True
            self.stack[-1].direct = True


def editable(source: str) -> list[Element]:
    """The editable elements of a page, in document order (their data-cms numbers)."""
    scan = Scanner(source)
    chosen: list[Element] = []
    picked: set[int] = set()
    for el in scan.elements:
        if el.skip or el.close_start is None or not el.direct or el.block_inside:
            continue
        p, inside = el.parent, False
        while p is not None:
            if id(p) in picked:
                inside = True
                break
            p = p.parent
        if inside:
            continue
        picked.add(id(el))
        chosen.append(el)
    return chosen


def title_range(source: str):
    return Scanner(source).title


def read(path: Path) -> str:
    """The file exactly as it is, line endings included."""
    with path.open(encoding="utf-8", newline="") as f:
        return f.read()


def write(path: Path, text: str) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        f.write(text)


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def site_pages() -> list[str]:
    return sorted(p.name for p in ROOT.glob("*.html"))


def shared_keys(elements: list[Element]) -> list[tuple[str, int] | None]:
    """(region, n) for each element inside a data-shared region: the n-th editable of that region."""
    counts: dict[str, int] = {}
    keys = []
    for el in elements:
        if el.shared:
            n = counts.get(el.shared, 0)
            counts[el.shared] = n + 1
            keys.append((el.shared, n))
        else:
            keys.append(None)
    return keys


def annotate(source: str, page: str) -> str:
    """The page with data-cms numbers and the editor loaded."""
    marks = []
    for i, el in enumerate(editable(source)):
        end = el.open_end - 1                         # the ">" of the start tag
        if source[end - 1] == "/":
            end -= 1
        marks.append((end, f' data-cms="{i}"'))
    out = source
    for pos, text in sorted(marks, reverse=True):
        out = out[:pos] + text + out[pos:]
    config = json.dumps({"page": page, "hash": digest(source), "pages": site_pages()})
    inject = (f'<link rel="stylesheet" href="/__cms/editor.css">\n'
              f"<script>window.__CMS = {config};</script>\n"
              f'<script src="/__cms/editor.js" defer></script>\n')
    at = out.lower().find("</head>")
    return out[:at] + inject + out[at:] if at >= 0 else inject + out


def replace_ranges(source: str, edits: list[tuple[int, int, str]]) -> str:
    for start, end, text in sorted(edits, reverse=True):
        source = source[:start] + text + source[end:]
    return source


def save(page: str, expected_hash: str, changes: dict[str, str], title: str | None) -> dict:
    path = ROOT / page
    if path.parent != ROOT or path.suffix != ".html" or not path.exists():
        return {"ok": False, "error": f"{page} is not a page of this site."}
    source = read(path)
    if digest(source) != expected_hash:
        return {"ok": False, "error": f"{page} changed on disk since you opened it. Reload the page (your unsaved edits will be lost) and make them again."}
    elements = editable(source)
    keys = shared_keys(elements)
    edits, shared_edits = [], []
    for k, new in changes.items():
        i = int(k)
        if not 0 <= i < len(elements):
            return {"ok": False, "error": "The page and the editor are out of step. Reload the page."}
        el = elements[i]
        old = source[el.open_end:el.close_start]
        edits.append((el.open_end, el.close_start, new))
        if keys[i] is not None:
            shared_edits.append((keys[i], old, new))
    if title is not None:
        tr = title_range(source)
        if tr:
            edits.append((tr[0], tr[1], html.escape(title, quote=False)))
    write(path, replace_ranges(source, edits))

    also = []
    if shared_edits:
        for other in site_pages():
            if other == page:
                continue
            opath = ROOT / other
            osrc = read(opath)
            oels = editable(osrc)
            okeys = shared_keys(oels)
            where = {key: el for key, el in zip(okeys, oels) if key is not None}
            oedits = []
            for key, old, new in shared_edits:
                el = where.get(key)
                if el is not None and osrc[el.open_end:el.close_start] == old:
                    oedits.append((el.open_end, el.close_start, new))
            if oedits:
                write(opath, replace_ranges(osrc, oedits))
                also.append(other)
    return {"ok": True, "also": also}


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def status() -> dict:
    st = git("status", "--porcelain")
    if st.returncode != 0:
        return {"ok": False, "error": st.stderr.strip() or "This folder is not a git repository."}
    branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    changed = [line[3:] for line in st.stdout.splitlines() if line.strip()]
    ahead = git("rev-list", "--count", "@{u}..HEAD")
    unpushed = int(ahead.stdout.strip()) if ahead.returncode == 0 else None
    return {"ok": True, "branch": branch, "changed": changed, "unpushed": unpushed}


def publish(message: str) -> dict:
    log = []

    def run(*args):
        r = git(*args)
        log.append("$ git " + " ".join(args) + "\n" + (r.stdout + r.stderr).strip())
        return r

    message = message.strip() or "Edit website text"
    if git("status", "--porcelain").stdout.strip():
        run("add", "-A")
        if run("commit", "-m", message).returncode != 0:
            return {"ok": False, "error": "The commit failed.", "log": "\n\n".join(log)}
    upstream = git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if upstream.returncode == 0:
        if run("pull", "--rebase").returncode != 0:
            run("rebase", "--abort")
            return {"ok": False, "error": "Someone else changed the same lines on GitHub. Your commit is saved on this computer but not pushed.", "log": "\n\n".join(log)}
        r = run("push")
    else:
        r = run("push", "-u", "origin", "HEAD")
    if r.returncode != 0:
        return {"ok": False, "error": "The push failed. Your commit is saved on this computer.", "log": "\n\n".join(log)}
    return {"ok": True, "log": "\n\n".join(log)}


class Handler(http.server.SimpleHTTPRequestHandler):
    edit_mode = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def log_message(self, fmt, *args):  # keep the terminal quiet
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def send_json(self, data: dict, code: int = 200):
        body = json.dumps(data).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        parts = [p for p in path.split("/") if p]
        if any(p.startswith(".") for p in parts) or (parts and parts[0] == "tools"):
            self.send_error(404)
            return
        if self.edit_mode and path.startswith("/__cms/"):
            name = path[len("/__cms/"):]
            if name == "status":
                self.send_json(status())
                return
            if name in ("editor.js", "editor.css"):
                body = (TOOLS / name).read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/javascript" if name.endswith(".js") else "text/css")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_error(404)
            return
        page = urllib.parse.unquote(path.lstrip("/")) or "index.html"
        if self.edit_mode and page.endswith(".html") and "/" not in page and (ROOT / page).exists():
            body = annotate(read(ROOT / page), page).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def do_POST(self):
        if not self.edit_mode:
            self.send_error(405)
            return
        # Only accept requests from the editor's own page.
        origin = self.headers.get("Origin")
        host = self.headers.get("Host", "")
        if origin and urllib.parse.urlparse(origin).netloc != host:
            self.send_error(403)
            return
        length = int(self.headers.get("Content-Length") or 0)
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            self.send_json({"ok": False, "error": "Bad request."}, 400)
            return
        path = urllib.parse.urlparse(self.path).path
        if path == "/__cms/save":
            self.send_json(save(data.get("page", ""), data.get("hash", ""), data.get("changes", {}), data.get("title")))
        elif path == "/__cms/publish":
            self.send_json(publish(data.get("message", "")))
        else:
            self.send_error(404)


def free_port(start: int) -> int:
    for port in range(start, start + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise SystemExit("No free port found.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--edit", action="store_true", help="switch the text editor on")
    ap.add_argument("--port", type=int, default=0, help="port to use (default: the first free one from 8000, or 8100 for --edit)")
    ap.add_argument("--no-browser", action="store_true", help="don't open a browser window")
    args = ap.parse_args()

    Handler.edit_mode = args.edit
    port = args.port or free_port(8100 if args.edit else 8000)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/"
    mode = "Editing" if args.edit else "Previewing"
    print(f"{mode} the Tangle website at {url}")
    print("Press Ctrl+C to stop.")
    if not args.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    sys.exit(main())

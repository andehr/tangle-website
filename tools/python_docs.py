"""Copy a built Tangle Python docs site into python-docs/<version>/ (used by update-docs.sh).

    python3 tools/python_docs.py <tangle repo> [--public-install]

Without --public-install the Install page is replaced by a short note, and dropped from
search, because its instructions point at the private repository.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent
OUT = SITE / "python-docs"

INSTALL_NOTE = """<h1 id="install">Install</h1>
<p>The Python library comes with the Tangle app: <strong>Show as Python</strong>, <strong>File ▸ Open in Jupyter</strong> and <strong>View ▸ Python Docs</strong> all use the copy inside it.</p>
<p>Instructions for installing the library on its own will be published here.</p>
"""


def version_of(built: Path) -> str:
    """The version the docs were built for, from their title ("... Tangle 0.19.0 Python docs")."""
    text = (built / "index.html").read_text(encoding="utf-8")
    m = re.search(r"<title>[^<]*Tangle ([0-9][^ <]*) Python docs", text)
    if not m:
        sys.exit("Couldn't find the version in the built docs' title.")
    return m.group(1)


def drop_page_toc(src: str) -> str:
    """Remove the Install page's table of contents (it lists the old headings)."""
    while True:
        start = src.find('<nav class="md-nav md-nav--secondary"')
        if start < 0:
            return src
        depth, i = 0, start
        while True:
            o, c = src.find("<nav", i), src.find("</nav>", i)
            if o != -1 and o < c:
                depth, i = depth + 1, o + 4
            else:
                depth, i = depth - 1, c + 6
                if depth == 0:
                    break
        src = src[:start] + src[i:]


def key(v: str):
    return tuple(int(x) if x.isdigit() else 0 for x in re.split(r"[.\-+]", v))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("repo", type=Path)
    ap.add_argument("--public-install", action="store_true")
    args = ap.parse_args()

    built = args.repo / "python" / "src" / "tangle" / "_docs"
    if not (built / "index.html").exists():
        sys.exit(f"No built docs in {built}. Run ./docs.sh build in the Tangle repository first.")
    version = version_of(built)
    dest = OUT / version
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(built, dest, ignore=shutil.ignore_patterns("*.tmpl", ".*"))

    if not args.public_install:
        page = dest / "install" / "index.html"
        src = page.read_text(encoding="utf-8")
        start = src.index('<article class="md-content__inner md-typeset">')
        start = src.index(">", start) + 1
        end = src.index("</article>", start)
        page.write_text(drop_page_toc(src[:start] + "\n" + INSTALL_NOTE + src[end:]), encoding="utf-8")
        search = dest / "search.json"
        data = json.loads(search.read_text(encoding="utf-8"))
        data["items"] = [i for i in data["items"] if not i["location"].startswith("install/")]
        data["items"].append({"location": "install/", "level": 1, "title": "Install",
                              "text": html.escape("Instructions for installing the library on its own will be published here."),
                              "path": ["Install"], "tags": []})
        search.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    versions = sorted((p.name for p in OUT.iterdir() if p.is_dir() and (p / "index.html").exists()), key=key)
    latest = versions[-1]
    (OUT / "index.html").write_text(f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Tangle Python docs</title>
<meta http-equiv="refresh" content="0; url={latest}/">
<link rel="canonical" href="{latest}/">
</head>
<body>
<p>The newest Python docs are for <a href="{latest}/">Tangle {latest}</a>.</p>
</body>
</html>
""", encoding="utf-8")
    (OUT / "versions.json").write_text(json.dumps({"latest": latest, "versions": versions[::-1]}, indent=1) + "\n", encoding="utf-8")
    print(f"Python docs for {version} copied into python-docs/{version}/ (newest: {latest}).")


if __name__ == "__main__":
    main()

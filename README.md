# Tangle website

The public website for Tangle. Plain HTML and CSS: no build step.

| | |
|---|---|
| `./run.sh` | Preview the site in your browser. |
| `./edit.sh` | Edit any text on any page in your browser, save it, and **Commit & push** from the toolbar. |

Both need Python 3 (already on most Macs; on Windows run them from Git Bash). Press Ctrl+C in the terminal to stop.

## Editing text

Run `./edit.sh`. A browser window opens with a toolbar along the top.

- Click any text and type. Changed text is outlined in amber.
- **Save** (or Ctrl+S / Cmd+S) writes your changes into the page's HTML file.
- Switch pages with the page menu. Links don't navigate while editing; Ctrl+click or Cmd+click follows one.
- The navigation bar and footer are the same on every page: change them on one page and the others follow.
- **Commit & push** records everything you've saved in git, with the note you type beside it, and pushes it to GitHub.

## Files

- `index.html`, `gallery.html`, `analyse.html`, `layouts.html`, `docs.html`: the pages.
- `assets/site.css`, `assets/site.js`: shared style and the hover-to-play gallery videos.
- `assets/img/`: every network picture and video is an export from Tangle.
- `tools/`: the preview server and the editor (not part of the site).

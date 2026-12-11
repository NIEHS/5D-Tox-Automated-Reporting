"""web_routes/guide_routes.py — the reader's guide to the code, as pages.

The guide is written as Markdown for a person (``docs/code-guide/``, and the
interface's chapter ``docs/ui-redesign/CODE-GUIDE.md``).  These routes show it
in the browser, so the first page of the interface can lead to it:

  GET /guide                   the guide's front page
  GET /guide/<chapter>         one chapter, by its file's name without ``.md``
  GET /guide/code?path=<path>  a file or a folder the guide names, shown
                               (``&show=<name>``: with that function or class
                               in a box of its own; web_routes.guide_code)

A name in a chapter's text that names a module, a function or a file is a link
to it.

A chapter is read each time it is asked for, so an edited chapter shows without
a restart.  Only the chapters listed by ``chapters()`` are served: a name that
is not one of them is a 404, whatever it looks like.
"""

from __future__ import annotations

import html as _html
import re
from pathlib import Path

import mistune
from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from web_routes import guide_code

router = APIRouter()

_REPO = Path(__file__).resolve().parent.parent
GUIDE_DIR = _REPO / "docs" / "code-guide"
#: The interface's chapter lives with the interface's documents.
INTERFACE_CHAPTER = _REPO / "docs" / "ui-redesign" / "CODE-GUIDE.md"
INTERFACE_SLUG = "08-the-interface"
FRONT = "README"

_markdown = mistune.create_markdown(plugins=["table", "math"])


def _draw_formulas(body: str) -> str:
    """A formula written in a chapter (``$$ … $$`` on lines of its own, or
    ``$ … $`` in a sentence) drawn as mathematics, in MathML, which a browser
    shows by itself: nothing is fetched from anywhere.  A formula that cannot
    be read is left as it was written, in a box, rather than dropped."""
    from latex2mathml.converter import convert

    def draw(tex: str, display: str) -> str:
        try:
            return convert(_html.unescape(tex).strip(), display=display)
        except Exception:                                   # noqa: BLE001 — shown, not lost
            return f"<code>{tex}</code>"

    body = re.sub(r'<div class="math">\$\$(.*?)\$\$</div>',
                  lambda m: f'<div class="formula">{draw(m.group(1), "block")}</div>', body, flags=re.S)
    return re.sub(r'<span class="math">\\\((.*?)\\\)</span>',
                  lambda m: draw(m.group(1), "inline"), body, flags=re.S)


def chapters() -> dict[str, Path]:
    """{slug: file} of every chapter there is, in order; the front page first."""
    found = {p.stem: p for p in GUIDE_DIR.glob("*.md")}
    if INTERFACE_CHAPTER.exists():
        found[INTERFACE_SLUG] = INTERFACE_CHAPTER
    ordered = {FRONT: found.pop(FRONT)} if FRONT in found else {}
    ordered.update(sorted(found.items()))
    return ordered


def _address(slug: str) -> str:
    return "/guide" if slug == FRONT else f"/guide/{slug}"


def _title(text: str, fallback: str) -> str:
    m = re.search(r"^# +(.+)$", text, flags=re.M)
    return m.group(1).strip() if m else fallback


def _point_links_at_pages(body: str, known: dict[str, Path]) -> str:
    """A link from one chapter's file to another's becomes a link between
    their pages; any other link is left as written."""
    def swap(m: re.Match) -> str:
        slug = Path(m.group(1)).stem
        if Path(m.group(1)).name == INTERFACE_CHAPTER.name:
            slug = INTERFACE_SLUG
        return f'href="{_address(slug)}"' if slug in known else m.group(0)
    return re.sub(r'href="([^"#:]+\.md)"', swap, body)


_STYLE = """
body { font: 16px/1.55 system-ui, -apple-system, "Segoe UI", sans-serif; color: #1f1f1f;
       margin: 0; background: #fff; }
header { border-bottom: 1px solid #e5e5e5; padding: 10px 24px; font-size: 14px; }
header a { margin-right: 18px; }
main { max-width: 1040px; margin: 0 auto; padding: 8px 24px 64px; }
nav.chapters { font-size: 14px; margin: 16px 0 0; line-height: 2; }
nav.chapters a { margin-right: 14px; white-space: nowrap; }
nav.chapters .here { font-weight: 600; }
a { color: #1677ff; text-decoration: none; } a:hover { text-decoration: underline; }
h1 { font-size: 30px; margin: 24px 0 12px; } h2 { margin-top: 36px; border-bottom: 1px solid #eee; padding-bottom: 4px; }
code { font: 13.5px ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; background: #f5f5f5;
       padding: 1px 4px; border-radius: 3px; }
pre { background: #f7f7f7; border: 1px solid #eee; border-radius: 6px; padding: 12px 14px; overflow-x: auto;
      line-height: 1.3; }
pre code { background: none; padding: 0; }
table { border-collapse: collapse; margin: 14px 0; font-size: 15px; }
th, td { border: 1px solid #e3e3e3; padding: 6px 10px; text-align: left; vertical-align: top; }
th { background: #fafafa; }
.formula { margin: 14px 0 18px; padding: 14px 18px; background: #f8fafc; border: 1px solid #e2e8f0;
           border-radius: 8px; overflow-x: auto; }
math { font-size: 1.08em; } .formula math { font-size: 1.2em; }
blockquote { border-left: 3px solid #d9d9d9; margin: 12px 0; padding: 2px 14px; color: #555; }
"""


def render(slug: str) -> str | None:
    """The page of one chapter, or None when there is no such chapter."""
    known = chapters()
    path = known.get(slug)
    if path is None:
        return None
    text = path.read_text(encoding="utf-8")
    body = guide_code.link_names(_point_links_at_pages(_draw_formulas(_markdown(text)), known))
    links = []
    for other, file in known.items():
        label = "The guide" if other == FRONT else _title(file.read_text(encoding="utf-8"), other)
        here = ' class="here"' if other == slug else ""
        links.append(f'<a{here} href="{_address(other)}">{_html.escape(label)}</a>')
    return _shell(_title(text, slug), f"<nav class=\"chapters\">{' '.join(links)}</nav>{body}")


def _shell(title: str, body: str) -> str:
    """One page of the guide: the same frame around a chapter and around code."""
    return (
        "<!doctype html><html lang=\"en-US\"><head><meta charset=\"utf-8\">"
        f"<title>{_html.escape(title)}</title>"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<style>{_STYLE}{guide_code.STYLE}</style></head><body>"
        "<header><a href=\"/app\">Potency reports</a><a href=\"/guide\">The guide to the code</a>"
        "<a href=\"/docs\">The API page</a></header>"
        f"<main>{body}</main></body></html>"
    )


def _page(slug: str) -> HTMLResponse:
    page = render(slug)
    if page is None:
        return HTMLResponse("<p>There is no such chapter. <a href=\"/guide\">The guide</a></p>", status_code=404)
    return HTMLResponse(page)


@router.get("/guide", response_class=HTMLResponse)
async def guide_front():
    """The reader's guide to the code: its front page."""
    return _page(FRONT)


@router.get("/guide/code", response_class=HTMLResponse)
async def guide_code_page(path: str, show: str | None = None):
    """A file or a folder the guide names, shown: the function or class asked
    for in a box of its own, then the whole file with its lines numbered."""
    page = guide_code.file_page(path, show) or guide_code.folder_page(path)
    if page is None:
        return HTMLResponse("<p>The guide does not show this. <a href=\"/guide\">The guide</a></p>", status_code=404)
    return HTMLResponse(_shell(*page))


@router.get("/guide/{chapter}", response_class=HTMLResponse)
async def guide_chapter(chapter: str):
    """One chapter of the reader's guide to the code."""
    return _page(chapter)

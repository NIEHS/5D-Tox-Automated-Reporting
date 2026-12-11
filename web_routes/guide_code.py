"""web_routes/guide_code.py — the code the guide names, found and shown.

The reader's guide (web_routes/guide_routes.py) names modules, functions and
files in ``code type``.  This module turns such a name into the place it names,
and draws that place as a page: the function or class asked for in a box of its
own, then the whole file with its lines numbered.

    resolve(token)          "workflow.steps.validate_step" -> (workflow/steps.py, "validate_step")
    link_names(html)        every name in a chapter's text that resolves, made a link
    file_page(rel, name)    one file as a page (None when it may not be shown)
    folder_page(rel)        one folder: its files, each with its own first sentence

What may be shown is a closed list (``SHOWN``): the first-party code, the
declarations it reads and the documents the guide points at.  Nothing else of
the repository is served — no study, no settings, no output — and a file behind
the wall of the earlier front ends is not shown either.

HTTP-free: the routes are in guide_routes.
"""

from __future__ import annotations

import ast
import html as _html
import re
import time
from pathlib import Path
from urllib.parse import quote

from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import TextLexer, get_lexer_for_filename
from pygments.util import ClassNotFound

REPO = Path(__file__).resolve().parent.parent

#: The Python packages of the application, by the name the code imports them
#: under, and where each is.
PACKAGES: dict[str, str] = {
    name: name for name in (
        "common", "workflow", "safeguards", "pipeline", "tables", "genomics", "document_model",
        "narrative", "rendering", "styling_export", "knowledge_base", "web_routes", "ui_api",
        "tooling")
}
PACKAGES["bmdx_pipe"] = "packages/bmdx-pipe/src/bmdx_pipe"

#: Folders whose files may be shown, and single files besides.
SHOWN: tuple[str, ...] = (
    *sorted(set(PACKAGES.values())), "notebooks", "templates", "profiles", "vocab", "crawl_queries",
    "tests/unit", "tests/integration", "ui/src", "docs/code-guide", "docs/adr", "docs/ui-redesign",
)
SHOWN_FILES: tuple[str, ...] = (
    "CONTEXT.md", "CLAUDE.md", "run-server.sh", "tests/conftest.py", "docs/headless-report-generation.md",
    "docs/writing-rules-inventory.md",
)
#: Behind the wall of the earlier front ends (docs/ui-redesign/WALL.md).
WALLED: tuple[str, ...] = ("web_routes/compare_routes.py", "rendering/bits_compare_page.py")

SUFFIXES = {".py", ".md", ".yaml", ".yml", ".ts", ".tsx", ".sh", ".java", ".toml"}
_SKIPPED_PARTS = {"__pycache__", "node_modules", "retired", ".ipynb_checkpoints"}
_MAX_BYTES = 1_500_000


# ---------------------------------------------------------------------------
# What may be shown
# ---------------------------------------------------------------------------

def _inside_shown(rel: str) -> bool:
    return rel in SHOWN_FILES or any(rel == root or rel.startswith(root + "/") for root in SHOWN)


def _clean(rel: str) -> str | None:
    """``rel`` as a path under the repository, or None when it leaves it."""
    rel = rel.strip().strip("/")
    if not rel or rel.startswith(".") or "\\" in rel:
        return None
    target = (REPO / rel).resolve()
    try:
        return target.relative_to(REPO.resolve()).as_posix()
    except ValueError:
        return None


def shown_file(rel: str) -> Path | None:
    """The file at ``rel``, when it is one the guide may show."""
    rel = _clean(rel) or ""
    path = REPO / rel
    if (not rel or rel in WALLED or not _inside_shown(rel) or path.suffix not in SUFFIXES
            or _SKIPPED_PARTS & set(path.parts) or not path.is_file()
            or path.stat().st_size > _MAX_BYTES):
        return None
    return path


def shown_folder(rel: str) -> Path | None:
    """The folder at ``rel``, when its files may be shown."""
    rel = _clean(rel) or ""
    path = REPO / rel
    if not rel or not _inside_shown(rel) or _SKIPPED_PARTS & set(path.parts) or not path.is_dir():
        return None
    return path


def address(rel: str, name: str | None = None) -> str:
    """The page of a file (at one of its names) or of a folder."""
    return f"/guide/code?path={quote(rel)}" + (f"&amp;show={quote(name)}" if name else "")


# ---------------------------------------------------------------------------
# Where a name is defined in a file
# ---------------------------------------------------------------------------

def _python_names(tree: ast.AST) -> dict[str, tuple[int, int]]:
    """{name: (first line, last line)} of what a module defines at its top:
    functions, classes, assigned names; and ``Class.method`` for methods."""
    out: dict[str, tuple[int, int]] = {}
    for node in getattr(tree, "body", []):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            first = min([node.lineno, *(d.lineno for d in node.decorator_list)])
            out[node.name] = (first, node.end_lineno or node.lineno)
            if isinstance(node, ast.ClassDef):
                for sub in node.body:
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        out[f"{node.name}.{sub.name}"] = (sub.lineno, sub.end_lineno or sub.lineno)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    out.setdefault(target.id, (node.lineno, node.end_lineno or node.lineno))
    return out


_TS_DEF = r"^(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:function|const|class|interface|type|enum)\s+{name}\b"


def lines_of(path: Path, name: str) -> tuple[int, int] | None:
    """The lines ``name`` is defined on in ``path``, or None when it is not
    found there.  A Python name is found exactly; in TypeScript, from its
    declaration to the line its block closes on."""
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix == ".py":
        try:
            names = _python_names(ast.parse(text))
        except SyntaxError:
            return None
        if name in names:
            return names[name]
        # "method" given without its class
        hits = [span for key, span in names.items() if key.endswith(f".{name}")]
        return hits[0] if len(hits) == 1 else None
    if path.suffix in (".ts", ".tsx"):
        lines = text.split("\n")
        start = next((i for i, line in enumerate(lines)
                      if re.match(_TS_DEF.format(name=re.escape(name)), line)), None)
        if start is None:
            return None
        opening = lines[start].rstrip()
        if not opening.endswith(("{", "(", "[", "=", "=>", ",", "|", "&")):
            return (start + 1, start + 1)          # a declaration on one line
        end = next((j for j in range(start + 1, len(lines)) if re.match(r"^[}\])]", lines[j])), start)
        return (start + 1, end + 1)
    return None


# ---------------------------------------------------------------------------
# From a name in the guide's text to the place it names
# ---------------------------------------------------------------------------

def _module_file(parts: list[str]) -> str | None:
    root = PACKAGES.get(parts[0])
    if root is None:
        return None
    base = "/".join([root, *parts[1:]])
    for rel in (f"{base}.py", f"{base}/__init__.py"):
        if shown_file(rel):
            return rel
    return None


_index: dict = {"at": 0.0, "names": {}, "modules": {}, "files": {}, "stems": {}}
_INDEX_SECONDS = 120


def _indexes() -> dict:
    """What a bare name can mean, gathered once and kept two minutes: the
    names defined at the top of the modules, the modules by their own name,
    every shown file by its file name, and the files that are not Python (the
    front end's, the Java helpers) by their name without its ending."""
    if time.monotonic() - _index["at"] < _INDEX_SECONDS and _index["at"]:
        return _index
    names: dict[str, list[str]] = {}
    modules: dict[str, list[str]] = {}
    for root in sorted(set(PACKAGES.values())):
        for path in sorted((REPO / root).rglob("*.py")):
            rel = path.relative_to(REPO).as_posix()
            if shown_file(rel) is None:
                continue
            if path.stem != "__init__":
                modules.setdefault(path.stem, []).append(rel)
            try:
                found = _python_names(ast.parse(path.read_text(encoding="utf-8", errors="replace")))
            except SyntaxError:
                continue
            for name in found:
                if "." not in name:
                    names.setdefault(name, []).append(rel)
    files: dict[str, list[str]] = {}
    stems: dict[str, list[str]] = {}
    for root in SHOWN:
        for path in sorted((REPO / root).rglob("*")) if (REPO / root).is_dir() else []:
            rel = path.relative_to(REPO).as_posix()
            if path.suffix not in SUFFIXES or shown_file(rel) is None:
                continue
            if rel not in files.setdefault(path.name, []):
                files[path.name].append(rel)
            if path.suffix in (".ts", ".tsx", ".java") and ".test." not in path.name:
                stems.setdefault(path.name.split(".")[0], []).append(rel)
    _index.update(at=time.monotonic(), names=names, modules=modules, files=files, stems=stems)
    return _index


#: Where a step's guarded twin and a page's wrapper of it live: when a name is
#: defined there and in one other module, the other module is the one meant.
_WRAPPERS = ("safeguards/guarded.py", "ui_api/", "web_routes/", "tooling/")


def _only(found: list[str] | None) -> str | None:
    """The one place of ``found``; with several, the one that is not a
    wrapper of the others; None when it is still not one."""
    if not found:
        return None
    if len(found) > 1:
        found = [rel for rel in found if not rel.startswith(_WRAPPERS)] or found
    return found[0] if len(found) == 1 else None


def _bare(token: str) -> tuple[str, str | None] | None:
    """A name with no package before it, when it can mean one thing only."""
    index = _indexes()
    if "_" in token.strip("_") or re.search(r"[A-Z]", token):
        rel = _only(index["modules"].get(token))
        if rel:
            return (rel, None)
        rel = _only(index["names"].get(token))
        if rel:
            return (rel, token)
    if re.search(r"[A-Z]", token):
        rel = _only(index["stems"].get(token))
        if rel:
            return (rel, token if lines_of(REPO / rel, token) else None)
    return None


def resolve(token: str) -> tuple[str, str | None] | None:
    """The place a name in the guide's text names: ``(file or folder, the name
    defined there or None)``; None when it names no place the guide shows.

    Understood, in this order: a path (``workflow/steps.py``, ``workflow/``);
    a module, and what it defines (``workflow.steps.validate_step``,
    ``workflow.engine.WorkflowEngine.state``); a file by its name alone
    (``background_server.py``), when one file has it; a bare name that can
    mean one thing only — a module's own name or a name defined in one
    module, when it has an underscore or a capital in it (so that no ordinary
    word is taken for code), and a file of the front end or a Java helper by
    its name; and a name inside such a one (``WorkflowEngine.state``,
    ``latex_export.load_session_data``).  Parentheses of a call are ignored."""
    token = re.sub(r"\([^()]*\)", "", token.strip())      # a call is its function
    if not token or len(token) > 120 or re.search(r"[\s<>*…(){}\[\]=,;]", token):
        return None
    # a path
    if "/" in token or token in SHOWN_FILES:
        rel = _clean(token)
        if rel and shown_file(rel):
            return (rel, None)
        if rel and shown_folder(rel):
            return (rel, None)
        return None
    # a module, and what it defines
    parts = token.split(".")
    if parts[0] in PACKAGES and all(re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", p) for p in parts):
        for k in range(len(parts), 0, -1):
            rel = _module_file(parts[:k])
            if rel is None:
                continue
            rest = parts[k:]
            if not rest:
                return (rel, None)
            for name in (".".join(rest), rest[0]):
                if lines_of(REPO / rel, name):
                    return (rel, name)
            return (rel, None)
        return None
    # a file by its name alone
    if re.fullmatch(r"[\w.-]+\.[a-z]+", token) and Path(token).suffix in SUFFIXES:
        rel = _only(_indexes()["files"].get(token))
        return (rel, None) if rel else None
    # a bare name, or a name inside one (a module's function, a class's method)
    if re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", token):
        return _bare(token)
    if all(re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", p) for p in parts) and len(parts) in (2, 3):
        owner = _bare(parts[0]) or ((_only(_indexes()["files"].get(parts[0] + ".ts")), None)
                                    if _indexes()["files"].get(parts[0] + ".ts") else None)
        if owner and owner[0]:
            rel, inside = owner
            for name in filter(None, (".".join([inside, *parts[1:]]) if inside else None,
                                      ".".join(parts[1:]), parts[-1])):
                if lines_of(REPO / rel, name):
                    return (rel, name)
    return None


def link_names(body: str) -> str:
    """A chapter's HTML with every name that names a place made a link to it.
    A diagram or a block of code is left as written; so is a name that is
    already inside a link."""
    def swap(m: re.Match) -> str:
        found = resolve(_html.unescape(m.group(1)))
        if found is None:
            return m.group(0)
        return f'<a class="code" href="{address(*found)}">{m.group(0)}</a>'
    pieces = re.split(r"(<pre>.*?</pre>|<a\b.*?</a>)", body, flags=re.S)
    return "".join(piece if i % 2 else re.sub(r"<code>([^<]+)</code>", swap, piece)
                   for i, piece in enumerate(pieces))


# ---------------------------------------------------------------------------
# The pages
# ---------------------------------------------------------------------------

_formatter_css = HtmlFormatter(style="default").get_style_defs(".box")

STYLE = _formatter_css + """
.box { border: 1px solid #d9d9d9; border-radius: 8px; margin: 12px 0 28px; overflow: hidden; background: #fbfbfb; }
.box .head { background: #f0f2f5; border-bottom: 1px solid #d9d9d9; padding: 7px 14px; font-size: 14px;
             display: flex; justify-content: space-between; gap: 16px; }
.box .head .what { font-weight: 600; }
.box .head .where { color: #666; }
.box pre { margin: 0; border: 0; border-radius: 0; background: none; padding: 12px 14px; overflow-x: auto;
           font: 13px/1.45 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
.box .linenos { color: #9a9a9a; user-select: none; padding-right: 14px; }
.box .hll { background: #fff7d6; display: block; }
.crumbs { font-size: 14px; margin: 18px 0 0; color: #666; }
.about { white-space: pre-wrap; font: 15px/1.5 system-ui, sans-serif; color: #333; background: #fffbe6;
         border: 1px solid #ffe58f; border-radius: 8px; padding: 12px 16px; margin: 12px 0 24px; }
ul.files { list-style: none; padding: 0; } ul.files li { padding: 6px 0; border-bottom: 1px solid #f0f0f0; }
ul.files .lines { color: #999; font-size: 13px; margin-left: 8px; } ul.files .says { color: #444; display: block; }
a.code code { color: #1677ff; }
h1 code { font-size: 24px; background: none; padding: 0; }
"""


def _lexer(path: Path):
    try:
        return get_lexer_for_filename(path.name, stripnl=False)
    except ClassNotFound:
        return TextLexer(stripnl=False)


def _box(what: str, where: str, code: str, path: Path, *, first: int = 1,
         marked: tuple[int, int] | None = None, anchors: bool = False) -> str:
    formatter = HtmlFormatter(
        linenos="inline", linenostart=first, nowrap=False, cssclass="highlight",
        hl_lines=list(range(marked[0], marked[1] + 1)) if marked else [],
        lineanchors="L" if anchors else "", anchorlinenos=False)
    return (f'<div class="box"><div class="head"><span class="what">{_html.escape(what)}</span>'
            f'<span class="where">{_html.escape(where)}</span></div>'
            f"{highlight(code, _lexer(path), formatter)}</div>")


def _crumbs(rel: str, *, folder: bool = False) -> str:
    parts = rel.split("/")
    if folder:
        parts[-1] += "/"
    out = ['<a href="/guide">The guide</a>']
    for i, part in enumerate(parts[:-1]):
        folder = "/".join(parts[: i + 1])
        out.append(f'<a href="{address(folder)}">{_html.escape(part)}</a>' if shown_folder(folder)
                   else _html.escape(part))
    out.append(f"<strong>{_html.escape(parts[-1])}</strong>")
    return f'<p class="crumbs">{" / ".join(out)}</p>'


def _own_words(path: Path) -> str:
    """What a Python module says of itself: its opening description."""
    if path.suffix != ".py":
        return ""
    try:
        return (ast.get_docstring(ast.parse(path.read_text(encoding="utf-8", errors="replace"))) or "").strip()
    except SyntaxError:
        return ""


def file_page(rel: str, name: str | None = None) -> tuple[str, str] | None:
    """``(title, body)`` of one file's page: the name asked for in a box of
    its own when the file defines it, then the whole file.  None when the
    file is not one the guide shows."""
    path = shown_file(rel)
    if path is None:
        return None
    rel = path.relative_to(REPO).as_posix()
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.split("\n")
    body = [_crumbs(rel), f"<h1><code>{_html.escape(rel)}</code></h1>"]
    span = lines_of(path, name) if name else None
    if name and span:
        first, last = span
        body.append(_box(name, f"lines {first}–{last} of {rel}", "\n".join(lines[first - 1:last]) + "\n",
                         path, first=first))
        body.append(f'<p><a href="#L-{first}">Where it stands in the file</a>, below.</p>')
    elif name:
        body.append(f"<p>No definition of <code>{_html.escape(name)}</code> was found in this file; "
                    "the whole file follows.</p>")
    says = _own_words(path)
    if says and not span:
        body.append(f'<div class="about">{_html.escape(says)}</div>')
    body.append(_box("The whole file", f"{len(lines):,} lines", text, path, marked=span, anchors=True))
    return (f"{name} · {rel}" if name and span else rel, "".join(body))


def folder_page(rel: str) -> tuple[str, str] | None:
    """``(title, body)`` of one folder's page: its folders, then its files,
    each with its size and the first sentence of its own description."""
    folder = shown_folder(rel)
    if folder is None:
        return None
    rel = folder.relative_to(REPO).as_posix()
    body = [_crumbs(rel, folder=True), f"<h1><code>{_html.escape(rel)}/</code></h1>"]
    folders, files = [], []
    for child in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        child_rel = f"{rel}/{child.name}"
        if child.is_dir() and shown_folder(child_rel) and not child.name.startswith((".", "_")):
            folders.append(f'<li><a href="{address(child_rel)}"><code>{_html.escape(child.name)}/</code></a></li>')
        elif shown_file(child_rel):
            count = child.read_text(encoding="utf-8", errors="replace").count("\n")
            says = " ".join(_own_words(child).split("\n\n")[0].split())
            files.append(f'<li><a href="{address(child_rel)}"><code>{_html.escape(child.name)}</code></a>'
                         f'<span class="lines">{count:,} lines</span>'
                         f'<span class="says">{_html.escape(says)}</span></li>')
    if folders:
        body.append(f'<h2>Folders</h2><ul class="files">{"".join(folders)}</ul>')
    body.append(f'<h2>Files</h2><ul class="files">{"".join(files)}</ul>' if files
                else "<p>No file here is one the guide shows.</p>")
    return (f"{rel}/", "".join(body))

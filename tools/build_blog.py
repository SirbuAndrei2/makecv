#!/usr/bin/env python3
"""The blog: Markdown articles in content/blog/<slug>.md → /blog and /blog/<slug>.

Not run on its own: tools/build_pages.py calls build() after the content pages, so the blog gets the same header,
footer, head, GA snippet, ads and JSON-LD as every other page, and sitemap.xml stays one file with one owner.

    python3 tools/build_pages.py

Article file (the article factory in ../article-agent copies published articles here, content/ is in .assetsignore):

    ---
    title: How a resume gets read            # H1; <title> is "<title> | MakeCV"
    description: One or two sentences.        # meta description, the /blog list, "Keep reading" cards
    date: 2026-12-24                          # ISO date or date-time: datePublished, newest first on /blog
    updated: 2026-12-30                       # optional: dateModified and sitemap lastmod (default: date)
    category: Resume and CV writing
    tags: [resume, ATS]                       # JSON-LD keywords, article:tag
    draft: true                               # optional: a draft is never published
    source: {book: ..., location: ...}        # internal, never rendered
    cover: {src: /img/blog/x.jpg, alt: ...}   # optional: image above the text and og:image
    ---
    Markdown body: ## / ### headings, paragraphs, lists (nested too), > quotes, `code`, ``` fences, tables,
    **bold**, *italic*, [links](/blog/other-slug/), ![images](/img/...). Raw HTML is escaped, not passed through.

Output (Cloudflare html_handling "drop-trailing-slash" serves blog/<slug>/index.html at /blog/<slug>, and
/blog/<slug>/ redirects there): blog/index.html and blog/<slug>/index.html. Canonicals, sitemap and internal links use
the served form: no trailing slash. Links written as /blog/x/ or /ats-resume/ are rewritten to /blog/x, /ats-resume,
and every root-relative link must point at a page or file that exists (the build fails otherwise). A folder in blog/
whose article was removed or turned back into a draft is deleted.

Python 3 standard library only: the front matter is read by a small YAML subset (maps, lists, quoted, plain and
block scalars, flow [..] / {..}) and the body by a small Markdown converter, both below.
"""
import html
import json
import re
import shutil
import struct
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POSTS = ROOT / "content" / "blog"
OUT = ROOT / "blog"
SITE = "https://makecv.org"
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
AUTHOR = {"@type": "Organization", "name": "The MakeCV team", "url": f"{SITE}/about"}
# "Keep reading" falls back to these guides while there are fewer than two other articles.
FALLBACK_RELATED = ["/how-to-write-a-resume", "/resume-examples", "/ats-resume"]
INDEX = {"path": "/blog", "title": "Articles on Resumes, Job Search and Interviews | MakeCV",
         "description": "Articles from the MakeCV team on writing a resume, looking for work, interviews and career "
                        "moves: specific steps you can use today.",
         "h1": "Articles", "nav_label": "Articles",
         "lead": "Practical articles from the MakeCV team on resumes and CVs, the job search, interviews and career "
                 "moves. Newest first."}


def esc(s):
    return html.escape(s, quote=True)


# ─────────────────────────── YAML subset (front matter) ───────────────────────────

class YamlError(ValueError):
    pass


def _strip_comment(s):
    """Drop a ' #' comment outside quotes."""
    q = None
    for i, ch in enumerate(s):
        if q:
            if ch == q and not (q == '"' and i and s[i - 1] == "\\"):
                q = None
        elif ch in "'\"" and (i == 0 or s[i - 1] in " \t[{,:"):
            q = ch
        elif ch == "#" and (i == 0 or s[i - 1] in " \t"):
            return s[:i].rstrip()
    return s.rstrip()


def _unquote(s):
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] == "'":
        return s[1:-1].replace("''", "'")
    if len(s) >= 2 and s[0] == s[-1] == '"':
        try:
            return json.loads(s.replace("\\/", "/"))
        except ValueError:
            raise YamlError(f"bad double-quoted string: {s}")
    return _scalar(s)


def _scalar(s):
    s = s.strip()
    if s in ("true", "True", "TRUE"):  # YAML 1.2 core schema, as the factory's `yaml` package: yes/no stay strings
        return True
    if s in ("false", "False", "FALSE"):
        return False
    if s in ("null", "Null", "NULL", "~", ""):
        return None
    if re.fullmatch(r"[-+]?\d+", s):
        return int(s)
    if re.fullmatch(r"[-+]?\d*\.\d+", s):
        return float(s)
    return s  # dates stay strings


def _flow(s):
    """[a, "b, c", d] or {k: v, k2: v2} (one level of nesting is enough for front matter)."""
    s = s.strip()
    inner, parts, depth, q, cur = s[1:-1], [], 0, None, ""
    for ch in inner:
        if q:
            cur += ch
            if ch == q:
                q = None
        elif ch in "'\"":
            q = ch
            cur += ch
        elif ch in "[{":
            depth += 1
            cur += ch
        elif ch in "]}":
            depth -= 1
            cur += ch
        elif ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur)
    if s[0] == "[":
        return [_value_inline(p) for p in parts]
    out = {}
    for p in parts:
        k, sep, v = p.partition(":")
        if not sep:
            raise YamlError(f"bad flow mapping entry: {p}")
        out[_unquote(k)] = _value_inline(v)
    return out


def _value_inline(v):
    v = v.strip()
    if v[:1] in "[{" and v[-1:] in "]}":
        return _flow(v)
    return _unquote(v)


def parse_yaml(text):
    lines = [l.rstrip("\r") for l in text.split("\n")]
    pos = [0]

    def indent(l):
        return len(l) - len(l.lstrip(" "))

    def meaningful(i):
        return i < len(lines) and lines[i].strip() and not lines[i].lstrip().startswith("#")

    def skip_blank():
        while pos[0] < len(lines) and not meaningful(pos[0]):
            pos[0] += 1

    def block_scalar(header, parent_ind):
        style, chomp = header[0], ("-" if "-" in header else "+" if "+" in header else "")
        body, ind = [], None
        while pos[0] < len(lines):
            l = lines[pos[0]]
            if l.strip() and indent(l) <= parent_ind:
                break
            if l.strip() and ind is None:
                ind = indent(l)
            body.append(l[ind:] if ind is not None and l.strip() else "")
            pos[0] += 1
        while body and not body[-1]:
            body.pop()
        if style == "|":
            out = "\n".join(body)
        else:  # folded: single newlines become spaces, blank lines stay newlines
            out, prev_blank = "", True
            for b in body:
                if not b:
                    out += "\n"
                    prev_blank = True
                else:
                    out += ("" if prev_blank else " ") + b
                    prev_blank = False
        return out if chomp == "-" else out + "\n"

    def multiline_value(first, parent_ind):
        """A plain or quoted scalar that continues on more-indented lines."""
        text = first
        while pos[0] < len(lines):
            l = lines[pos[0]]
            if l.strip() and indent(l) <= parent_ind:
                break
            text += "\n" + l.strip() if l.strip() else "\n"
            pos[0] += 1
        t = text.strip()
        if t[:1] in "\"'":
            # fold the line breaks inside a quoted scalar the way YAML does: one break = space, blank line = \n
            t = re.sub(r"[ \t]*\n[ \t]*\n[ \t]*", "\x01", t)
            t = re.sub(r"[ \t]*\n[ \t]*", " ", t).replace("\x01", "\n")
            if t[0] == '"':
                t = t.replace("\\\n", "")
            return _unquote(t)
        if t[:1] in "[{":
            return _flow(re.sub(r"\s*\n\s*", " ", t))
        t = re.sub(r"\n\n+", "\x01", t)
        return _scalar(re.sub(r"\s*\n\s*", " ", t).replace("\x01", "\n"))

    def value_after(rest, ind):
        """The value of `key: rest` (or `- rest`) at indent `ind`."""
        rest = _strip_comment(rest).strip() if not rest.strip()[:1] in "\"'" else rest.strip()
        if rest[:1] in "|>" and re.fullmatch(r"[|>][-+]?\d?", rest):
            return block_scalar(rest, ind)
        if rest == "":
            skip_blank()
            if pos[0] < len(lines):
                l = lines[pos[0]]
                child = indent(l)
                if child > ind or (child == ind and l.lstrip().startswith("- ")):
                    return node(child)
            return None
        return multiline_value(rest, ind)

    def node(ind):
        skip_blank()
        if pos[0] >= len(lines):
            return None
        if lines[pos[0]].lstrip().startswith("- ") or lines[pos[0]].strip() == "-":
            out = []
            while True:
                skip_blank()
                if pos[0] >= len(lines):
                    break
                l = lines[pos[0]]
                if indent(l) != ind or not (l.lstrip().startswith("- ") or l.strip() == "-"):
                    break
                rest = l.strip()[1:].lstrip()
                pos[0] += 1
                if re.match(r"^[^\s'\"\[{][^:]*:(\s|$)", rest):  # "- key: value" → a map item
                    sub_ind = ind + (len(l.lstrip()) - len(rest))
                    lines.insert(pos[0], " " * sub_ind + rest)
                    out.append(node(sub_ind))
                else:
                    out.append(value_after(rest, ind))
            return out
        out = {}
        while True:
            skip_blank()
            if pos[0] >= len(lines):
                break
            l = lines[pos[0]]
            if indent(l) != ind:
                if indent(l) > ind:
                    raise YamlError(f"unexpected indentation: {l.strip()}")
                break
            m = re.match(r"""^(?:"([^"]*)"|'([^']*)'|([^:#][^:]*?))\s*:(?:\s+(.*)|\s*)$""", l.strip())
            if not m:
                raise YamlError(f"expected 'key: value', got: {l.strip()}")
            key = m.group(1) if m.group(1) is not None else m.group(2) if m.group(2) is not None else m.group(3)
            pos[0] += 1
            out[key] = value_after(m.group(4) or "", ind)
        return out

    skip_blank()
    if pos[0] < len(lines) and indent(lines[pos[0]]) != 0:
        raise YamlError("front matter must start at column 0")
    result = node(0)
    skip_blank()
    if pos[0] < len(lines):
        raise YamlError(f"could not read: {lines[pos[0]].strip()}")
    return result if result is not None else {}


def split_front_matter(text):
    m = re.match(r"^\ufeff?---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)(.*)$", text, re.S)
    if not m:
        raise YamlError("no front matter (--- at the top)")
    return parse_yaml(m.group(1)), m.group(2)


# ─────────────────────────── Markdown ───────────────────────────

FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})\s*([\w+-]*)")
ATX = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))?(?:[ \t]+#+)?[ \t]*$")
HR = re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")
QUOTE = re.compile(r"^ {0,3}> ?")
ITEM = re.compile(r"^( {0,3})([-*+]|\d{1,9}[.)])([ \t]+|$)")
TABLE_SEP = re.compile(r"^ {0,3}\|?[ \t]*:?-+:?[ \t]*(\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$")


class Md:
    """Markdown → HTML for one article. `links` collects every href/src so the build can check them."""

    def __init__(self, fix_href):
        self.fix_href = fix_href
        self.links = []
        self.ids = set()

    # ── inline ──
    def inline(self, text):
        store = []

        def keep(h):
            store.append(h)
            return f"\x00{len(store) - 1}\x00"

        text = re.sub(r"\\([\\`*_{}\[\]()#+\-.!|~<>])", lambda m: keep(esc(m.group(1))), text)
        text = re.sub(r"(`+)(.+?)\1", lambda m: keep(f"<code>{esc(m.group(2).strip())}</code>"), text, flags=re.S)
        text = re.sub(r"<((?:https?://|mailto:)[^>\s]+)>", lambda m: keep(self.link(m.group(1), esc(m.group(1)))), text)
        url = r"((?:[^()\s]|\([^()\s]*\))+)(?:\s+\"([^\"]*)\")?"
        text = re.sub(r"!\[([^\]]*)\]\(" + url + r"\)", lambda m: keep(self.image(m.group(2), m.group(1), m.group(3))), text)
        text = re.sub(r"\[((?:[^\[\]]|\[[^\]]*\])+)\]\(" + url + r"\)",
                      lambda m: keep(self.link(m.group(2), self.inline(m.group(1)), m.group(3))), text)
        text = html.escape(text, quote=False)  # text, not an attribute: keep ' and " as they are
        text = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<strong>\1</strong>", text, flags=re.S)
        text = re.sub(r"(?<![\w])__(?=\S)(.+?)(?<=\S)__(?![\w])", r"<strong>\1</strong>", text, flags=re.S)
        text = re.sub(r"\*(?=\S)(.+?)(?<=\S)\*", r"<em>\1</em>", text, flags=re.S)
        text = re.sub(r"(?<![\w])_(?=\S)(.+?)(?<=\S)_(?![\w])", r"<em>\1</em>", text, flags=re.S)
        text = re.sub(r"~~(?=\S)(.+?)(?<=\S)~~", r"<del>\1</del>", text, flags=re.S)
        text = re.sub(r"(?: {2,}|\\)\n", "<br>\n", text)
        while "\x00" in text:
            text = re.sub(r"\x00(\d+)\x00", lambda m: store[int(m.group(1))], text)
        return text

    def link(self, href, inner, title=None):
        href = self.fix_href(href.strip("<>"))
        if re.match(r"^\s*(javascript|data|vbscript):", href, re.I):
            raise ValueError(f"unsafe link {href!r}")
        self.links.append(href)
        t = f' title="{esc(title)}"' if title else ""
        return f'<a href="{esc(href)}"{t}>{inner}</a>'

    def image(self, src, alt, title=None):
        src = self.fix_href(src.strip("<>"))
        self.links.append(src)
        size = image_size(src)
        wh = f' width="{size[0]}" height="{size[1]}"' if size else ""
        t = f' title="{esc(title)}"' if title else ""
        return f'<img src="{esc(src)}" alt="{esc(alt)}"{wh}{t} loading="lazy" decoding="async">'

    def heading_id(self, html_text):
        base = re.sub(r"[^a-z0-9]+", "-", strip_tags(html_text).lower()).strip("-")[:60].strip("-") or "section"
        hid, n = base, 2
        while hid in self.ids:
            hid, n = f"{base}-{n}", n + 1
        self.ids.add(hid)
        return hid

    # ── blocks ──
    def starts_block(self, line):
        return bool(FENCE.match(line) or ATX.match(line) or HR.match(line) or QUOTE.match(line)
                    or (ITEM.match(line) and ITEM.match(line).group(3) != ""
                        and (not ITEM.match(line).group(2)[0].isdigit() or ITEM.match(line).group(2)[:-1] == "1")))

    def blocks(self, lines, tight=False):
        out, i, n = [], 0, len(lines)
        while i < n:
            line = lines[i]
            if not line.strip():
                i += 1
                continue
            m = FENCE.match(line)
            if m:
                fence, lang, code = m.group(1), m.group(2), []
                i += 1
                while i < n and not re.match(r"^ {0,3}" + re.escape(fence[0]) + "{" + str(len(fence)) + r",}\s*$", lines[i]):
                    code.append(lines[i])
                    i += 1
                i += 1
                cls = f' class="language-{esc(lang)}"' if lang else ""
                out.append(f"<pre><code{cls}>{esc(chr(10).join(code))}</code></pre>")
                continue
            m = ATX.match(line)
            if m:
                level = max(2, len(m.group(1)))  # the page H1 is the title: a "# x" in the body becomes an h2
                inner = self.inline((m.group(2) or "").strip())
                out.append(f'<h{level} id="{self.heading_id(inner)}">{inner}</h{level}>')
                i += 1
                continue
            if HR.match(line):
                out.append("<hr>")
                i += 1
                continue
            if QUOTE.match(line):
                q = []
                while i < n and lines[i].strip() and (QUOTE.match(lines[i]) or not self.starts_block(lines[i])):
                    q.append(QUOTE.sub("", lines[i], count=1))
                    i += 1
                out.append("<blockquote>\n" + "\n".join(self.blocks(q)) + "\n</blockquote>")
                continue
            if ITEM.match(line):
                html_list, i = self.parse_list(lines, i)
                out.append(html_list)
                continue
            if "|" in line and i + 1 < n and TABLE_SEP.match(lines[i + 1]) and "-" in lines[i + 1]:
                html_table, i = self.parse_table(lines, i)
                out.append(html_table)
                continue
            para = [line.lstrip()]
            i += 1
            while i < n and lines[i].strip() and not self.starts_block(lines[i]) and not (
                    "|" in lines[i] and i + 1 < n and TABLE_SEP.match(lines[i + 1])):
                para.append(lines[i].lstrip())
                i += 1
            text = self.inline("\n".join(para).rstrip())
            out.append(text if tight else f"<p>{text}</p>")
        return out

    def parse_list(self, lines, i):
        first = ITEM.match(lines[i])
        ordered = first.group(2)[0].isdigit()
        base = len(first.group(1))
        start = int(first.group(2)[:-1]) if ordered else 1
        items, loose, n = [], False, len(lines)
        while i < n:
            m = ITEM.match(lines[i])
            if not m or m.group(2)[0].isdigit() != ordered or len(m.group(1)) > base + 1:
                break
            content = len(m.group(0)) if m.group(3) else len(m.group(0)) + 1
            body = [lines[i][len(m.group(0)):]]
            i += 1
            while i < n:
                l = lines[i]
                if not l.strip():
                    j = i
                    while j < n and not lines[j].strip():
                        j += 1
                    if j < n and len(lines[j]) - len(lines[j].lstrip()) >= content:
                        body.extend([""] * (j - i))  # the item goes on after a blank line: a loose list
                        loose = True
                        i = j
                        continue
                    nxt = ITEM.match(lines[j]) if j < n else None
                    if nxt and nxt.group(2)[0].isdigit() == ordered and len(nxt.group(1)) <= base + 1:
                        loose = True  # blank line between two items
                        i = j
                    break  # else i stays on the blank line, which ends the list
                ind = len(l) - len(l.lstrip())
                if ind >= content:
                    body.append(l[content:])
                elif self.starts_block(l) or ITEM.match(l):
                    break
                else:
                    body.append(l.strip())  # lazy continuation of the item's paragraph
                i += 1
            items.append(body)
        rendered = []
        for body in items:
            parts = self.blocks(body, tight=not loose)
            rendered.append("<li>" + "\n".join(parts) + "</li>")
        tag = "ol" if ordered else "ul"
        st = f' start="{start}"' if ordered and start != 1 else ""
        return f"<{tag}{st}>\n" + "\n".join(rendered) + f"\n</{tag}>", i

    def parse_table(self, lines, i):
        def cells(l):
            l = l.strip()
            if l.startswith("|"):
                l = l[1:]
            if l.endswith("|") and not l.endswith("\\|"):
                l = l[:-1]
            return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", l)]
        head = cells(lines[i])
        aligns = []
        for c in cells(lines[i + 1]):
            aligns.append("center" if c.startswith(":") and c.endswith(":") else "right" if c.endswith(":")
                          else "left" if c.startswith(":") else "")
        i += 2
        rows = []
        while i < len(lines) and lines[i].strip() and "|" in lines[i]:
            rows.append(cells(lines[i]))
            i += 1

        def tds(row, tag):
            row = (row + [""] * len(head))[:len(head)]
            cellhtml = []
            for c, a in zip(row, aligns + [""] * len(head)):
                style = ' style="text-align:%s"' % a if a else ""
                cellhtml.append(f"<{tag}{style}>{self.inline(c)}</{tag}>")
            return "".join(cellhtml)
        body = "".join(f"<tr>{tds(r, 'td')}</tr>" for r in rows)
        return (f'<div class="table-wrap"><table><thead><tr>{tds(head, "th")}</tr></thead>'
                f"<tbody>{body}</tbody></table></div>"), i

    def convert(self, text):
        lines = text.replace("\r\n", "\n").replace("\t", "    ").split("\n")
        parts = self.blocks(lines)
        for k, p in enumerate(parts):  # the first paragraph is the lead (bigger type; the phone ad goes after it)
            if p.startswith("<p>"):
                parts[k] = '<p class="lead">' + p[3:]
                break
        return "\n".join(parts)


def strip_tags(s):
    return html.unescape(re.sub(r"<[^>]+>", "", s)).strip()


# ─────────────────────────── images ───────────────────────────

def image_size(src):
    """(width, height) of a local PNG / JPEG / GIF / WebP, so the browser reserves its space; None otherwise."""
    if not src.startswith("/") or src.startswith("//"):
        return None
    f = ROOT / src.split("?")[0].split("#")[0].lstrip("/")
    try:
        data = f.read_bytes()
    except OSError:
        return None
    try:
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            return struct.unpack(">II", data[16:24])
        if data[:6] in (b"GIF87a", b"GIF89a"):
            return struct.unpack("<HH", data[6:10])
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            kind = data[12:16]
            if kind == b"VP8 ":
                w, h = struct.unpack("<HH", data[26:30])
                return w & 0x3FFF, h & 0x3FFF
            if kind == b"VP8L":
                b = data[21:25]
                return 1 + (((b[1] & 0x3F) << 8) | b[0]), 1 + (((b[3] & 0xF) << 10) | (b[2] << 2) | ((b[1] & 0xC0) >> 6))
            if kind == b"VP8X":
                return 1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little")
        if data[:2] == b"\xff\xd8":
            i = 2
            while i < len(data) - 9:
                if data[i] != 0xFF:
                    i += 1
                    continue
                marker = data[i + 1]
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    h, w = struct.unpack(">HH", data[i + 5:i + 9])
                    return w, h
                i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
    except (struct.error, IndexError):
        return None
    return None


# ─────────────────────────── articles ───────────────────────────

def iso(value, field, src):
    """'2026-12-24' or '2026-12-24T09:00:00Z' → (sort key, the string as written)."""
    s = str(value).strip()
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        sys.exit(f"{src}: {field} must be an ISO date (2026-12-24) or date-time, got {s!r}")
    return dt.replace(tzinfo=None).isoformat(), s


def fix_href(href):
    """Internal links in the served form: makecv.org → root-relative, no trailing slash, no .html."""
    if href.startswith(SITE + "/") or href == SITE:
        href = href[len(SITE):] or "/"
    if not href.startswith("/") or href.startswith("//"):
        return href
    m = re.match(r"^([^?#]*)(.*)$", href)
    path, rest = m.group(1), m.group(2)
    if path.endswith(".html"):
        path = path[:-5]
        path = path[:-len("/index")] if path.endswith("/index") else path
    if len(path) > 1:
        path = path.rstrip("/") or "/"
    return path + rest


def load_posts():
    posts, errors = [], []
    if not POSTS.is_dir():
        return posts
    for f in sorted(POSTS.glob("*.md")):
        src = f"content/blog/{f.name}"
        slug = f.stem
        try:
            data, body = split_front_matter(f.read_text(encoding="utf-8"))
        except (YamlError, UnicodeDecodeError) as e:
            errors.append(f"{src}: {e}")
            continue
        if not isinstance(data, dict):
            errors.append(f"{src}: front matter is not a map")
            continue
        if data.get("draft") is True:
            print(f"skip {src} (draft)")
            continue
        if not SLUG.match(slug):
            errors.append(f"{src}: the file name is the URL slug: lowercase letters, digits and hyphens only")
            continue
        miss = [k for k in ("title", "description", "date", "category") if not data.get(k)]
        if miss:
            errors.append(f"{src}: front matter is missing {miss}")
            continue
        title = re.sub(r"\s*[|·–—-]\s*MakeCV\s*$", "", str(data["title"]).strip())
        tags = data.get("tags") or []
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",") if t.strip()]
        sort_key, published = iso(data["date"], "date", src)
        _, updated = iso(data.get("updated") or data["date"], "updated", src)
        cover = data.get("cover") or None
        if cover and (not isinstance(cover, dict) or not cover.get("src") or not cover.get("alt")):
            errors.append(f"{src}: cover needs src and alt")
            continue
        md = Md(fix_href)
        try:
            body_html = md.convert(body)
        except ValueError as e:
            errors.append(f"{src}: {e}")
            continue
        if cover:
            cover = {"src": fix_href(str(cover["src"])), "alt": str(cover["alt"])}
            md.links.append(cover["src"])
        posts.append({"slug": slug, "src": src, "path": f"/blog/{slug}", "title": title, "h1": title,
                      "description": " ".join(str(data["description"]).split()), "category": str(data["category"]),
                      "tags": [str(t) for t in tags], "published": published, "updated": updated, "sort": sort_key,
                      "cover": cover, "body": body_html, "links": md.links})
    if errors:
        sys.exit("blog: " + "\n      ".join(errors))
    posts.sort(key=lambda p: (p["sort"], p["slug"]), reverse=True)
    return posts


def check_links(posts, known):
    bad = []
    for p in posts:
        for href in p["links"]:
            if not href.startswith("/") or href.startswith("//"):
                continue
            path = re.split(r"[?#]", href)[0] or "/"
            if path in known:
                continue
            if "." in path.rsplit("/", 1)[-1] and (ROOT / path.lstrip("/")).is_file():
                continue
            bad.append(f"{p['src']}: link to unknown page {href}"
                       + (" (an article that is missing or still a draft)" if path.startswith("/blog/") else ""))
    if bad:
        sys.exit("blog: " + "\n      ".join(bad))


def pages(posts):
    """Page metas for build_pages.render(): the /blog index, then one per article."""
    newest = max((p["updated"][:10] for p in posts), default=None)
    out = []
    for p in posts:
        others = [q for q in posts if q is not p]
        others.sort(key=lambda q: q["category"] != p["category"])  # same category first, newest first within
        related = [q["path"] for q in others[:4]]
        related += [r for r in FALLBACK_RELATED if len(related) < 2 and r not in related][:max(0, 2 - len(related))]
        image = p["cover"]["src"] if p["cover"] and p["cover"]["src"].startswith("/") else None
        cover_html = ""
        if p["cover"]:
            size = image_size(p["cover"]["src"])
            wh = f' width="{size[0]}" height="{size[1]}"' if size else ""
            cover_html = (f'<figure class="post-cover"><img src="{esc(p["cover"]["src"])}" alt="{esc(p["cover"]["alt"])}"'
                          f'{wh} fetchpriority="high"></figure>\n')
        tags = "".join(f'<meta property="article:tag" content="{esc(t)}">\n' for t in p["tags"])
        out.append({
            "path": p["path"], "out": OUT / p["slug"] / "index.html", "lang": "en", "group": "blog",
            "src": p["src"], "src_label": p["src"], "main_class": "blog-post", "title": f'{p["title"]} | MakeCV', "description": p["description"], "h1": p["h1"],
            "nav_label": p["title"], "blurb": p["description"], "updated": p["updated"][:10],
            "published": p["published"], "modified": p["updated"], "image": image,
            "crumbs": [["Home", "/"], ["Articles", "/blog"], [p["title"], p["path"]]],
            "related": related, "article_class": "post",
            "byline_html": post_meta(p),
            "ld_extra": {"author": AUTHOR, "datePublished": p["published"], "dateModified": p["updated"],
                         "articleSection": p["category"], **({"keywords": p["tags"]} if p["tags"] else {})},
            "head_extra": (f'<meta property="article:published_time" content="{esc(p["published"])}">\n'
                           f'<meta property="article:modified_time" content="{esc(p["updated"])}">\n'
                           f'<meta property="article:author" content="{SITE}/about">\n'
                           f'<meta property="article:section" content="{esc(p["category"])}">\n{tags}'),
            "body": cover_html + p["body"] + "\n{{cta}}\n",
        })
    if posts:
        items = "\n".join(
            f'<li class="post-item"><h2 class="post-title"><a href="{p["path"]}">{esc(p["title"])}</a></h2>'
            f'<p class="post-meta"><time datetime="{esc(p["published"])}">{PRETTY(p["published"][:10])}</time>'
            f' · <span class="post-cat">{esc(p["category"])}</span></p>'
            f'<p class="post-desc">{esc(p["description"])}</p></li>' for p in posts)
        body = f'<p class="lead">{esc(INDEX["lead"])}</p>\n<ul class="post-list">\n{items}\n</ul>\n{{{{cta}}}}\n'
    else:
        body = (f'<p class="lead">{esc(INDEX["lead"])}</p>\n'
                '<div class="post-empty"><p><strong>No articles yet.</strong> The first ones are being written. Until '
                'then, these guides cover the essentials:</p>\n<ul>'
                '<li><a href="/how-to-write-a-resume">How to write a resume</a>, section by section</li>'
                '<li><a href="/ats-resume">The ATS-friendly resume guide</a></li>'
                '<li><a href="/resume-examples">Resume examples for 12 jobs</a></li></ul></div>\n{{cta}}\n')
    out.insert(0, {
        "path": INDEX["path"], "out": OUT / "index.html", "lang": "en", "group": "blog-index", "src": "content/blog/",
        "src_label": "content/blog/*.md (tools/build_blog.py)", "main_class": "blog-list",
        "title": INDEX["title"], "description": INDEX["description"], "h1": INDEX["h1"],
        "nav_label": INDEX["nav_label"], "blurb": INDEX["description"], "updated": newest or "2026-12-24",
        "schema": "CollectionPage", "no_byline": True, "noindex": not posts,
        "itemlist": [[p["title"], p["path"]] for p in posts], "body": body,
    })
    return out


def post_meta(p):
    pub = f'<time datetime="{esc(p["published"])}">{PRETTY(p["published"][:10])}</time>'
    upd = ""
    if p["updated"][:10] != p["published"][:10]:
        upd = f'<span>· Updated <time datetime="{esc(p["updated"])}">{PRETTY(p["updated"][:10])}</time></span>'
    return (f'<p class="byline post-byline"><span class="post-cat">{esc(p["category"])}</span>'
            f'<span>By the MakeCV team</span><span>· {pub}</span>{upd}</p>')


PRETTY = None  # build_pages.pretty_date, set by build()


def build(pretty_date, known_paths):
    """Load and check the articles, delete folders of removed/draft ones; returns the page metas to render."""
    global PRETTY
    PRETTY = pretty_date
    posts = load_posts()
    check_links(posts, set(known_paths) | {"/blog"} | {p["path"] for p in posts})
    if OUT.is_dir():
        keep = {p["slug"] for p in posts}
        for d in sorted(OUT.iterdir()):
            if d.is_dir() and d.name not in keep:
                idx = d / "index.html"
                generated = idx.is_file() and "Generated by tools/build_pages.py" in idx.read_text(encoding="utf-8")
                if generated and all(x.name == "index.html" for x in d.iterdir()):
                    shutil.rmtree(d)
                    print(f"removed blog/{d.name}/ (its article is gone or a draft)")
                else:
                    print(f"note: blog/{d.name}/ has no article and was not generated here; left as is")
    update_llms(posts)
    return pages(posts)


def update_llms(posts):
    """llms.txt lists every page: keep its "## Articles" section (just before "## About") in step with the blog."""
    f = ROOT / "llms.txt"
    text = f.read_text(encoding="utf-8")
    lines = [f"- [All articles]({SITE}/blog): practical articles from the MakeCV team, newest first."
             + ("" if posts else " None published yet.")]
    lines += [f"- [{p['title']}]({SITE}{p['path']}): {p['description']}" for p in posts]
    section = "## Articles\n" + "\n".join(lines) + "\n\n"
    text = re.sub(r"## Articles\n.*?\n\n(?=## )", "", text, flags=re.S)
    if "\n## About" not in text:
        sys.exit("llms.txt: no '## About' section to put '## Articles' before")
    text = text.replace("\n## About", "\n" + section + "## About", 1)
    f.write_text(text, encoding="utf-8")

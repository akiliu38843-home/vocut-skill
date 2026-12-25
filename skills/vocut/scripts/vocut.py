#!/usr/bin/env python3
"""Build a portable VoCut scroll essay from an editable UTF-8 manuscript."""

from __future__ import annotations

import argparse
import base64
from dataclasses import dataclass, field
from html import escape
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import urlsplit

ASSETS = Path(__file__).resolve().parents[1] / "assets"


@dataclass
class Beat:
    heading: str = ""
    paragraphs: list[str] = field(default_factory=list)
    kind: str = ""
    parts: list[str] = field(default_factory=list)
    sources: list[tuple[str, str]] = field(default_factory=list)
    line: int = 1
    raw: str = ""


@dataclass
class Story:
    title: str
    cover: Beat = field(default_factory=Beat)
    beats: list[Beat] = field(default_factory=list)
    byline: str = ""
    style: str = ""


def fields(value, line, pattern):
    parts = [part.strip() for part in value.split("|")]
    if not all(parts) or len(parts) != len(pattern.split("|")):
        raise ValueError(f"第 {line} 行需要 {pattern}")
    return parts


def parse_source(value, line):
    if "|" not in value:
        return value, ""
    label, link = fields(value, line, "出处名称 | https://…")
    try:
        url = urlsplit(link)
        if (url.scheme in ("http", "https") and url.hostname and not url.username
                and not url.password and url.port != 0 and "\\" not in link
                and not re.search(r'[\s<>"]', link)):
            return label, link
    except ValueError:
        pass
    raise ValueError(f"第 {line} 行的出处链接无效，请用完整的 http 或 https 网址，或只写出处名称")


def directive(story, beat, raw, line):
    key, _, value = raw.partition(" ")
    value = value.strip()
    is_cover = beat is story.cover
    if key == "@正文" and not value and not is_cover and not beat.kind:
        beat.kind = key
        return
    if not value:
        raise ValueError(f"第 {line} 行的 {key} 后需要空格和内容")
    if is_cover:
        if key == "@署名" and not story.byline:
            story.byline = value
            return
        if key == "@风格" and not story.style:
            if value not in STYLES:
                raise ValueError(f"第 {line} 行的风格可选 {'、'.join(STYLES)}")
            story.style = STYLES[value]
            return
        if key != "@封面":
            raise ValueError(f"第 {line} 行封面仅支持一次 @署名、@风格 和 @封面，正文请用 ## 分幕")
    elif key == "@出处":
        beat.sources.append(parse_source(value, line))
        return
    elif key not in ("@焦点", "@原话", "@对照", "@并列", "@先后", "@图"):
        raise ValueError(f"第 {line} 行不认识 {key}，可用 @焦点、@原话、@对照、@并列、@先后、@正文、@图、@出处")
    if beat.kind:
        raise ValueError(f"第 {line} 行重复指定画面，每幕选一种即可")
    beat.kind = key
    if key == "@对照":
        beat.parts = fields(value, line, "甲 | 甲的描述 | 乙 | 乙的描述")
    elif key in ("@并列", "@先后"):
        beat.parts = [p.strip() for p in value.split("|")]
        if len(beat.parts) < 2 or not all(beat.parts):
            raise ValueError(f"第 {line} 行请用 | 分开至少两项内容")
    elif key in ("@图", "@封面"):
        beat.parts = fields(value, line, "图片相对路径 | 图片说明")
    else:
        beat.parts = [value]


def parse(text: str, fallback: str) -> Story:
    story = Story(fallback)
    beat = story.cover
    buffer = []
    has_title = False

    def flush():
        if buffer:
            beat.paragraphs.append("\n".join(buffer))
            buffer.clear()

    # Preserve source line numbers even when omitting private Markdown comments.
    text = re.sub(r"<!--.*?-->", lambda m: "\n" * m[0].count("\n"), text, flags=re.S)
    if "<!--" in text or "-->" in text:
        raise ValueError("稿件有未闭合的 HTML 注释，请检查 <!-- 和 -->")
    if "\0" in text:
        raise ValueError("请用 UTF-8 纯文本或 Markdown 稿件")
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            flush()
        elif line.startswith(("# ", "## ")) or line in ("#", "##"):
            flush()
            mark, _, title = line.partition(" ")
            if not title.strip():
                raise ValueError(f"第 {n} 行标题为空")
            if mark == "#":
                if has_title or beat is not story.cover or beat.paragraphs:
                    raise ValueError(f"第 {n} 行只能在开头写一个 # 标题，分幕请用 ##")
                has_title = True
                story.title = title.strip()
            else:
                beat = Beat(heading=title.strip(), line=n)
                story.beats.append(beat)
        elif line.startswith("@"):
            flush()
            directive(story, beat, line, n)
        else:
            buffer.append(line.removeprefix("\\") if line.startswith("\\@") else line)
    flush()

    if not story.beats:
        if not story.cover.paragraphs:
            raise ValueError("只有标题或稿件为空，请补充实际讲稿段落")
        for paragraph in story.cover.paragraphs:
            # A plain draft has no editorial metadata. Keep every word and
            # promote the opening sentence, never manufacture a takeaway.
            boundary = re.search(r'[。！？]+[”’」』）》】]*|[.!?]+[”’")]*?(?=\s|$)|\n', paragraph)
            end = boundary.end() if boundary else len(paragraph)
            heading = paragraph[:end].strip()
            remainder = paragraph[end:].strip()
            story.beats.append(Beat(heading, [remainder] if remainder else [], raw=paragraph))
        story.cover.paragraphs.clear()
    else:
        for beat in story.beats:
            if not beat.paragraphs:
                raise ValueError(f"第 {beat.line} 行「{beat.heading}」缺少正文，请补充讲稿")
            if beat.kind == "@原话" and not beat.sources:
                raise ValueError(f"第 {beat.line} 行「{beat.heading}」的原话需要 @出处")
    return story


def picture(root, beat):
    if root is None:
        raise ValueError(f"「{beat.heading or '封面'}」需要图片，请用 --images 指定可分享的图片目录")
    name, alt = beat.parts
    root = root.resolve(strict=True)
    path = (root / name).resolve()
    if Path(name).is_absolute() or not path.is_relative_to(root):
        raise ValueError(f"图片必须位于授权的图片目录内，请用相对路径：{name}")
    if not path.is_file():
        raise ValueError(f"找不到图片：{name}")
    with path.open("rb") as stream:
        header = stream.read(12)
        if header.startswith(b"\x89PNG\r\n\x1a\n"):
            mime = "png"
        elif header.startswith(b"\xff\xd8\xff"):
            mime = "jpeg"
        elif header.startswith(b"RIFF") and header[8:] == b"WEBP":
            mime = "webp"
        else:
            raise ValueError(f"图片格式不支持：{name}，请用 PNG、JPEG 或 WebP")
        data = base64.b64encode(header + stream.read()).decode("ascii")
    return f'<img alt="{escape(alt)}" src="data:image/{mime};base64,{data}">'


STYLES = {"账簿": "ledger", "山水": "lake", "放映": "studio", "书页": "book"}


def style_for(story):
    """Editorial hints affect art direction only. Never infer labels or claims."""
    if story.style:
        return story.style
    subject = story.title + " " + story.byline
    if re.search(r"剪辑|分镜|镜头|摄影|影片|电影|画面|\b(film|cinema|editing)\b", subject, re.I):
        return "studio"
    if re.search(r"财政|经济|税|金融|货币|预算|贸易|商业|物价|银行|\b(taxes|tax|fiscal|finance|trade|budget)\b", subject, re.I):
        return "ledger"
    if re.search(r"山水|江湖|[山湖海江]记|夜航|山行|游记|泛舟|\b(lake|mountain|river)\b", subject, re.I):
        return "lake"
    if any(b.kind == "@图" for b in story.beats):
        return "studio"
    return "book"


def paragraphs(lines):
    return "".join(f"<p>{escape(p)}</p>" for p in lines)


def prose(lines):
    return f'<div class="copy">{paragraphs(lines)}</div>' if lines else ""


def references(beat, label):
    if not beat.sources:
        return ""
    sources = []
    for name, link in beat.sources:
        item = escape(name)
        if link:
            item = f'<a href="{escape(link)}" target="_blank" rel="noopener noreferrer">{item} ↗</a>'
        sources.append(f"<li>{item}</li>")
    return f'<aside><span>{label}</span><ul>{"".join(sources)}</ul></aside>'


# Only consecutive sentences that open with a year and agree in order.
# Keep offsets in the original text, even when the same words recur.
DATE = re.compile(r"(?P<prefix>(?:到了|到|在|早在|In )[ \t]*)?(?P<year>[0-9]{4})(?P<unit>[ \t]*年[，,]|, )")
BOUNDARY = re.compile(r"(?<=[。！？])|(?<=[.!?])(?=\s)|\n")


def chronology(lines):
    raw = "\n\n".join(lines)
    items = []
    first, last, previous = None, None, ""
    start = 0
    for stop in [m.start() for m in BOUNDARY.finditer(raw)] + [len(raw)]:
        chunk = raw[start:stop]
        offset = start + len(chunk) - len(chunk.lstrip())
        start = stop
        sentence = chunk.strip()
        m = DATE.match(sentence)
        if not m or (m["unit"] == ", " and not (m["prefix"] or "").startswith("In ")):
            continue
        if not sentence[m.end():].strip():
            continue
        if m["year"] <= previous or (last is not None and raw[last:offset].strip()):
            return None
        if first is None:
            first = offset
        last = stop
        previous = m["year"]
        # Use two aligned lines, preserving the entire sentence in DOM order.
        items.append(f'<li><span class="when">{escape(m["prefix"] or "")}<time>{previous}</time>{escape(m["unit"])}</span>'
                     f'<span>{escape(sentence[m.end():])}</span></li>')
    if len(items) < 2:
        return None
    left = raw[:first].strip()
    right = raw[last:].strip()
    return (prose(left.split("\n\n") if left else []) +
            f'<ol class="events">{"".join(items)}</ol>' + prose(right.split("\n\n") if right else []))


def ornament(style):
    # Reuse the cover's engraving in the diptych. Decorative, never a scale.
    symbols = {"ledger": ("lace", "0 0 600 600"), "lake": ("ripples", "0 620 1440 120")}
    if style not in symbols:
        return ""
    name, box = symbols[style]
    return (f'<svg aria-hidden="true" viewBox="{box}" fill="none" stroke="currentColor">'
            f'<use href="#{name}"/></svg>')


# A question can be the destination, not just the opening line.
QUESTION = re.compile(r'[？?][”’」』")]*$')
# Paired topic markers. Keep their actual punctuation and both clauses.
PAIRS = (
    ("过去", "现在|如今"), ("从前", "现在|如今"), ("以前", "现在|如今"),
    ("白天", "夜里|夜晚|晚上"), ("一方面", "另一方面"), ("原来", "后来"),
    ("起初", "后来"), ("当时", "如今|现在"), ("Before", "After"), ("Then", "Now"),
)


def reading_cue(beat):
    """Extract only visible cues. All spans are slices of the same paragraph."""
    raw = beat.raw
    if not raw:
        return None
    for first, second in PAIRS:
        pair = re.fullmatch(rf"({first}[，,] *)(.+?[。；.!;] *)({second})([，,] *)(.+)", raw, re.I)
        if pair:
            a, left, b, comma, right = map(escape, pair.groups())
            return "diptych", (f'<div class="pair"><p><strong>{a}</strong>{left}</p>'
                               f'<p><strong>{b}{comma}</strong>{right}</p></div>')
    if QUESTION.search(raw) and beat.paragraphs and not QUESTION.search(beat.heading):
        stop = max((m.end() for m in BOUNDARY.finditer(raw) if m.end() < len(raw)),
                   default=len(beat.heading))
        return "inquiry", (prose([raw[:stop]]) + f'<h2>{escape(raw[stop:].strip())}</h2>')
    character = re.search(r'[“「‘](.)[”」’]字', raw)
    if character:
        key = escape(character[1])
        left, right = raw[:character.start(1)], raw[character.end(1):]
        return "closeup", (f'<div aria-hidden="true" class="glyph">{key}</div>'
                           f'<div class="copy"><p>{escape(left)}<mark>{key}</mark>{escape(right)}</p></div>')
    if beat.paragraphs:
        # Repetition can be shown without guessing whether the phrases imply
        # agreement, order or causation. Preserve punctuation and all wording.
        phrases = [s for s in BOUNDARY.split(beat.paragraphs[0]) if s.strip()]
        stem = os.path.commonprefix(phrases).strip()
        if len(phrases) > 1 and stem and all(s.startswith(stem) and s != stem for s in phrases):
            items = "".join(f'<li><strong>{escape(stem)}</strong>{escape(s[len(stem):])}</li>'
                            for s in phrases)
            return "refrain", f'<h2>{escape(beat.heading)}</h2><ul>{items}</ul>'
    return None


def composition(beat, images, art_style):
    """Return an arrangement and its reading order. Explicit directions win."""
    parts = [escape(s) for s in beat.parts]
    heading = f"<h2>{escape(beat.heading)}</h2>"
    text = prose(beat.paragraphs)
    if beat.kind == "@图":
        figure = f'<figure>{picture(images, beat)}<figcaption>{parts[1]}</figcaption></figure>'
        return "evidence", f'{heading}{figure}{text}'
    if beat.kind == "@对照":
        detail = ornament(art_style)
        pair = "".join(f"<div>{detail}<dt>{a}</dt><dd>{b}</dd></div>" for a, b in zip(parts[::2], parts[1::2]))
        # Keep the prose outside the pair. Separate a closing thought only
        # when the author actually signals one.
        if len(beat.paragraphs) > 1 and re.match(
                r"所以|因此|总之|可见|归根结底|In short|So,|Thus,|Therefore,", beat.paragraphs[-1]):
            text = prose(beat.paragraphs[:-1]) + f'<p class="coda">{escape(beat.paragraphs[-1])}</p>'
        return "contrast", f'{heading}<dl class="compare">{pair}</dl>{text}'
    if beat.kind in ("@并列", "@先后"):
        ordered = beat.kind == "@先后"
        tag = "ol" if ordered else "ul"
        items = "".join(f'<li>{part}</li>' for part in parts)
        layout = "sequence" if ordered else "parallel"
        if not ordered and len(parts) == 3:
            layout = "branches"
        return layout, f'{heading}<{tag} class="group">{items}</{tag}>{text}'
    if beat.kind == "@原话":
        quote = parts[0]
        # Mark only a literal character explicitly discussed by the writer.
        word = re.search(r'[“「‘](.)[”」’]字', "\n".join(beat.paragraphs))
        if word and beat.parts[0].count(word[1]) == 1:
            left, right = beat.parts[0].split(word[1])
            quote = f'{escape(left)}<mark>{escape(word[1])}</mark>{escape(right)}'
        return "quotation", f'{heading}<blockquote>{quote}</blockquote>{text}'
    focus = f'<p class="focus">{parts[0]}</p>' if parts else ""
    if not beat.kind or beat.kind == "@焦点":
        dated = chronology([beat.raw] if beat.raw else beat.paragraphs)
        if dated:
            return "chronology", ("" if beat.raw else heading) + focus + dated
    if not beat.kind and (beat.raw or len(beat.paragraphs) == 1):
        # Literal field/value lines, not a guess about which side is right.
        rows = (beat.raw or beat.paragraphs[0]).splitlines()
        fields = [re.fullmatch(r"([^：:。！？]+)([：:]\s+|：)(.+)", row) for row in rows]
        if len(rows) > 1 and all(fields):
            pairs = "".join(f'<div><dt>{escape(m[1]+m[2])}</dt><dd>{escape(m[3])}</dd></div>'
                            for m in fields)
            return "register", ("" if beat.raw else heading) + f'<dl class="entries">{pairs}</dl>'
    cue = reading_cue(beat)
    if cue:
        return cue
    target = beat.parts[0] if focus else beat.heading
    if beat.kind != "@正文" and QUESTION.search(target):
        return "question", heading + focus + text
    if focus or (not text and beat.kind != "@正文"):
        return "statement", heading + focus + text
    return "essay", heading + text


def frontispiece(story, images, style, ui):
    title = escape(story.title)
    byline = escape(story.byline) if story.byline else ui("视频随笔", "Visual essay")
    art = ""
    if story.cover.kind:
        style = "photo"
        art = picture(images, story.cover)
    elif style in ("ledger", "lake"):
        art = (ASSETS / ("ledger.svg" if style == "ledger" else "cover.svg")).read_text("utf-8")
    elif style == "studio":
        art = '<div class="reel" aria-hidden="true"><i></i><i></i></div>'
    if style == "ledger":
        title = re.sub(r"^([^，,]+[，,])(.+)$", r"\1<span>\2</span>", title)
    return f"""
    <section id="cover" data-layout="{style}" class="cover" tabindex="-1">
      <div class="cover-copy"><p class="byline">{byline}</p>
        <h1>{title}</h1><div class="lead">{paragraphs(story.cover.paragraphs)}</div>
        <a class="start" href="#scene-1">{ui("开始阅读", "Read")} <span>↓</span></a>
      </div>
      <div class="art">{art}</div>
    </section>"""


def render(story, images=None, english=False):
    def ui(zh, en):
        return en if english else zh

    lang = ui("zh-CN", "en")
    title = escape(story.title)
    style = style_for(story)
    cover = frontispiece(story, images, style, ui)
    chapters = [f'<a href="#cover"><span>00</span>{title}</a>']
    scenes = []
    total = len(story.beats)
    for i, beat in enumerate(story.beats, 1):
        heading = escape(beat.heading)
        label = f'<span class="num">{i:02} / {total:02}</span>'
        layout, content = composition(beat, images, "" if story.cover.kind else style)
        source = references(beat, ui("出处", "Source"))
        chapters.append(f'<a href="#scene-{i}"><span>{i:02}</span>{heading}</a>')
        kind = "illustrated" if beat.kind else "plain"
        scenes.append(f"""
        <section class="beat {kind}" data-layout="{layout}" id="scene-{i}" tabindex="-1">
          <div class="scene {layout}">{label}{content}{source}</div>
        </section>""")
    css = (ASSETS / "story.css").read_text("utf-8")
    js = (ASSETS / "story.js").read_text("utf-8")
    viewer = ""
    if any(b.kind == "@图" for b in story.beats):
        viewer = f"""
<dialog class="viewer" aria-label="{ui('查看配图', 'View image')}">
  <div class="dialog-bar">
    <button id="zoom" data-fit="{ui('适应屏幕', 'Fit')}" data-full="{ui('原始尺寸', 'Actual size')}"></button>
    <form method="dialog"><button aria-label="{ui('关闭', 'Close')}">×</button></form>
  </div>
  <div class="canvas"></div>
</dialog>"""
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{title}</title>
<style>{css}</style>
</head>
<body data-style="{style}">
<header>
  <a class="brand" href="#cover" aria-label="{ui('返回封面', 'Cover')}">
    <svg aria-hidden="true" viewBox="0 0 32 24"><path fill="currentColor" d="M0 0h8l7 16-4 8zM14 24 24 0h8L22 24z"/></svg>VoCut
  </a>
  <nav hidden>
    <button id="motion" aria-pressed="true" data-on="{ui('动效开', 'Motion on')}" data-off="{ui('动效关', 'Motion off')}"></button>
    <button id="contents">{ui("目录", "Chapters")}</button>
    <button id="present" aria-pressed="false" data-back="{ui('阅读', 'Read')}">{ui("演示", "Present")}</button>
  </nav>
  <div class="track"><i></i></div>
</header>
<main>{cover}{"".join(scenes)}</main>
<footer><a href="#cover">{ui("回到开头", "Back to top")} ↑</a></footer>
<dialog id="chapters" aria-labelledby="index-title">
  <div class="dialog-bar"><b id="index-title">{ui("目录", "Chapters")}</b>
  <form method="dialog"><button aria-label="{ui('关闭', 'Close')}">×</button></form></div>
  {"".join(chapters)}
</dialog>{viewer}
<div class="controls" hidden>
  <button id="prev" aria-label="{ui('上一幕', 'Previous')}">←</button>
  <output aria-live="polite"></output>
  <button id="next" aria-label="{ui('下一幕', 'Next')}">→</button>
</div>
<script>{js}</script>
</body>
</html>
"""


def save(target, page, force):
    if target.suffix.lower() != ".html":
        raise ValueError("输出文件名请以 .html 结尾")
    if target.exists() and not force:
        raise ValueError(f"{target} 已存在，请换文件名或确认后加 --force")
    target.parent.mkdir(parents=True, exist_ok=True)
    if not force:
        # Exclusive creation works on filesystems without hard-link support.
        with target.open("x", encoding="utf-8", newline="") as stream:
            stream.write(page)
        return
    temp = tempfile.NamedTemporaryFile(dir=target.parent, delete=False)
    try:
        with temp:
            temp.write(page.encode("utf-8"))
        os.replace(temp.name, target)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def main():
    cli = argparse.ArgumentParser(description="VoCut · 把 UTF-8 讲稿做成一份离线滚动网页")
    cli.add_argument("script", type=Path, help="Markdown 或纯文本讲稿")
    cli.add_argument("-o", "--output", type=Path, help="输出 .html 文件，默认放在稿件旁")
    cli.add_argument("--images", type=Path, help="允许嵌入的本地配图目录")
    cli.add_argument("--lang", choices=["zh", "en"], default="zh", help="界面语言")
    cli.add_argument("--check", action="store_true", help="检查稿件与配图，不写文件")
    cli.add_argument("--force", action="store_true", help="允许替换已有的 HTML 成品")
    args = cli.parse_args()
    try:
        script = args.script
        target = args.output or script.with_suffix(".html")
        if not script.is_file():
            raise ValueError(f"找不到讲稿文件：{script}")
        if target.resolve() == script.resolve():
            raise ValueError("输出不能覆盖讲稿，请用 -o 另选文件")
        story = parse(script.read_text("utf-8-sig"), script.stem)
        page = render(story, args.images, args.lang == "en")
        count = sum(bool(beat.sources) for beat in story.beats)
        print(f"{story.title} · {len(story.beats)} 幕，其中 {count} 幕列有出处（未自动核实）")
        if not args.check:
            save(target, page, args.force)
            print(f"已生成 {target.resolve()}")
    except UnicodeDecodeError:
        cli.error("无法读取讲稿，请将文件另存为 UTF-8 纯文本或 Markdown")
    except (OSError, ValueError, RuntimeError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()

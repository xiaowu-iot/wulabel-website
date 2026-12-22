"""生成官网的多语言页面。

    python build-i18n.py                 生成 <语言>/index.html、<语言>/guide.html，给所有页面加语言切换
    python build-i18n.py --missing en    把 en 缺的词条写成 {中文: ""}，输出到 i18n-missing/en.json
    python build-i18n.py --check         检查各语言缺多少、译文里的标签和原文对不对得上

中文页面（根目录 index.html、guide.html）是原稿。<!--zh-only-->…<!--/zh-only--> 包住的内容只在简体中文页面显示，
<!--intl … intl--> 注释里的内容只在其他语言页面显示（比如联系方式：国外用不了微信，换成邮箱和 GitHub）。按段落（p、li、h1… 里面可以带链接、粗体）切成词条，
键是这段的中文 HTML，译文在 i18n/<语言>.json；没翻译的先用英文，英文也没有就保留中文。

教程正文不走词条：Wulabel 仓库里 docs/i18n/<语言>/使用教程-详细版.md 是整篇翻译好的教程，
先用 build-guide.ps1 生成 <语言>/guide.html，再用这里的词条翻页头页脚。没有译稿的语言，教程链接指向英文版。
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

import build_faq

ROOT = Path(__file__).resolve().parent
# Wulabel 仓库的位置，默认和本仓库放在同一个上级目录；用环境变量 WULABEL_REPO 可以指定别处
TOOL_REPO = Path(os.environ.get("WULABEL_REPO") or ROOT.parent / "xlabel")
SITE = "https://wulabel.xiaowuiot.com"
PAGES = ["index.html", "guide.html"]
# 问题排查页只有中文、英文，由 build_faq.py 从 Wulabel 仓库的文档生成
FAQ = "faq.html"
LANGS = [
    ("zh", "zh-CN", "简体中文"),
    ("zh-TW", "zh-TW", "繁體中文"),
    ("en", "en", "English"),
    ("ja", "ja", "日本語"),
    ("ko", "ko", "한국어"),
    ("es", "es", "Español"),
    ("pt", "pt", "Português"),
    ("ru", "ru", "Русский"),
    ("de", "de", "Deutsch"),
    ("fr", "fr", "Français"),
    ("vi", "vi", "Tiếng Việt"),
    ("id", "id", "Bahasa Indonesia"),
]
CODES = [c for c, _, _ in LANGS]
HAN = re.compile(r"[㐀-鿿豈-﫿]")
INLINE = {"a", "span", "b", "strong", "em", "i", "u", "code", "br", "small", "kbd", "sup", "sub", "img", "svg", "mark", "s"}
SKIP = {"style", "script", "svg"}
VOID = {"br", "img", "meta", "link", "input", "hr", "source", "area", "base", "col", "embed", "wbr"}
ATTRS = {"alt", "title", "placeholder", "aria-label"}


class Node:
    def __init__(self, tag, attrs, s0, s1, parent):
        self.tag, self.attrs, self.s0, self.s1, self.parent = tag, dict(attrs), s0, s1, parent
        self.e0 = self.e1 = s1
        self.children: list[Node] = []


class Tree(HTMLParser):
    def __init__(self, text: str):
        super().__init__(convert_charrefs=False)
        self.text = text
        self.lines = [0]
        for m in re.finditer("\n", text):
            self.lines.append(m.end())
        self.root = Node("#root", [], 0, 0, None)
        self.root.e0 = self.root.e1 = len(text)
        self.cur = self.root
        self.feed(text)
        self.close()

    def off(self) -> int:
        line, col = self.getpos()
        return self.lines[line - 1] + col

    def handle_starttag(self, tag, attrs):
        s0 = self.off()
        n = Node(tag, attrs, s0, s0 + len(self.get_starttag_text()), self.cur)
        self.cur.children.append(n)
        if tag in VOID:
            n.e0 = n.e1 = n.s1
        else:
            self.cur = n

    def handle_startendtag(self, tag, attrs):
        s0 = self.off()
        n = Node(tag, attrs, s0, s0 + len(self.get_starttag_text()), self.cur)
        n.e0 = n.e1 = n.s1
        self.cur.children.append(n)

    def handle_endtag(self, tag):
        s = self.off()
        node = self.cur
        while node is not self.root and node.tag != tag:
            node = node.parent
        if node is self.root:
            return
        node.e0 = s
        node.e1 = self.text.index(">", s) + 1
        self.cur = node.parent


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def mask_svg(html: str) -> tuple[str, list[str]]:
    svgs: list[str] = []

    def rep(m):
        svgs.append(m.group(0))
        return "{svg%d}" % len(svgs)

    return re.sub(r"<svg\b.*?</svg>", rep, html, flags=re.S), svgs


def segments(text: str):
    """(开始, 结束, 原文) 列表：要翻译的段落 HTML 和属性值"""
    # 注释换成等长空格（位置不变），不翻译
    text = re.sub(r"<!--.*?-->", lambda m: " " * len(m.group(0)), text, flags=re.S)
    tree = Tree(text)
    out = []

    def direct_text(n: Node) -> str:
        parts, pos = [], n.s1
        for c in n.children:
            parts.append(text[pos:c.s0])
            pos = c.e1
        parts.append(text[pos:n.e0])
        return "".join(parts)

    def attrs(n: Node):
        for k, v in n.attrs.items():
            if v and HAN.search(v) and (k in ATTRS or (k == "content" and n.tag == "meta")):
                m = re.search(r'\b%s\s*=\s*"([^"]*)"' % re.escape(k), text[n.s0:n.s1])
                if m:
                    out.append((n.s0 + m.start(1), n.s0 + m.end(1), m.group(1)))

    def walk_attrs(n: Node):
        attrs(n)
        for c in n.children:
            if c.tag not in ("style", "script"):
                walk_attrs(c)

    def visit(n: Node):
        if n.tag in SKIP:
            return
        inner = text[n.s1:n.e0]
        if not HAN.search(re.sub(r"<[^>]+>", "", inner)):
            return
        if n.tag != "#root" and all(c.tag in INLINE for c in n.children) and HAN.search(direct_text(n)):
            out.append((n.s1, n.e0, inner))
            return
        # 有块级子元素：子元素各自处理，夹在中间的中文文字单独成段
        pos = n.s1
        for c in n.children + [None]:
            end = c.s0 if c else n.e0
            chunk = text[pos:end]
            if HAN.search(chunk):
                lead = len(chunk) - len(chunk.lstrip())
                out.append((pos + lead, pos + len(chunk.rstrip()), chunk.strip()))
            if c:
                visit(c)
                pos = c.e1

    visit(tree.root)
    walk_attrs(tree.root)
    return sorted(out)


def key_of(raw: str) -> str:
    return norm(mask_svg(raw)[0])


def load(lang: str) -> dict:
    p = ROOT / "i18n" / f"{lang}.json"
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def translate(text: str, lang: str) -> str:
    d, en = load(lang), load("en")
    edits = []
    for s, e, raw in segments(text):
        masked, svgs = mask_svg(raw)
        k = norm(masked)
        v = d.get(k) or en.get(k)
        if not v:
            continue
        for i, svg in enumerate(svgs, 1):
            v = v.replace("{svg%d}" % i, svg)
        edits.append((s, e, v))
    for s, e, v in reversed(edits):
        text = text[:s] + v + text[e:]
    return text


def fix_urls(html: str) -> str:
    """子目录页面里的相对地址补上 ../（同语言的 index.html、guide.html 互链不用改）"""

    def rep(m):
        attr, url = m.group(1), m.group(2)
        if re.match(r"(https?:|#|/|mailto:|data:|javascript:|\.\./)", url) or re.match(r"(index|guide|faq)\.html", url):
            return m.group(0)
        return f'{attr}="../{url}"'

    return re.sub(r'\b(href|src)="([^"]*)"', rep, html)


def faq_links(html: str, lang: str) -> str:
    """没有问题排查页的语言：繁体链到中文页，其他链到英文页"""
    if lang in build_faq.SOURCES:
        return html
    return html.replace(f'href="{FAQ}', f'href="../{FAQ}' if lang == "zh-TW" else f'href="../en/{FAQ}')


def has_page(lang: str, page: str) -> bool:
    return (ROOT / page).exists() if lang == "zh" else (ROOT / lang / page).exists()


def page_href(from_lang: str, to_lang: str, page: str) -> str:
    if not has_page(to_lang, page):
        page = "index.html"
    if from_lang == "zh":
        return page if to_lang == "zh" else f"{to_lang}/{page}"
    return f"../{page}" if to_lang == "zh" else (page if to_lang == from_lang else f"../{to_lang}/{page}")


def put(html: str, name: str, block: str, anchor: str, before: bool = True, css: bool = False) -> str:
    """把 block 放在 anchor 前（或后），用注释标记，重复运行会替换旧的（样式表里用 CSS 注释）"""
    a, b = ("/*%s*/", "/*/%s*/") if css else ("<!--%s-->", "<!--/%s-->")
    html = re.sub(re.escape(a % name) + ".*?" + re.escape(b % name), "", html, flags=re.S)
    # 以前用 HTML 注释包过样式，一起清掉
    html = re.sub(r"<!--%s-->.*?<!--/%s-->" % (name, name), "", html, flags=re.S)
    piece = (a % name) + block + (b % name)
    i = html.find(anchor)
    if i < 0:
        return html
    if not before:
        i += len(anchor)
    return html[:i] + piece + html[i:]


SWITCH_CSS = (
    ".lang-switch{height:36px;border:1px solid var(--line,#e3e8ef);border-radius:8px;background:var(--bg-card,#fff);"
    "color:var(--text,#1a2230);padding:0 8px;font-size:14px;cursor:pointer;max-width:140px}"
    "@media(max-width:1080px){.nav-links{display:none}}"
)


def decorate(html: str, lang: str, page: str) -> str:
    html = re.sub(r'<html lang="[^"]*"', '<html lang="%s"' % dict((c, h) for c, h, _ in LANGS)[lang], html, count=1)
    opts = "".join(
        f'<option value="{c}" data-href="{page_href(lang, c, page)}"{" selected" if c == lang else ""}>{name}</option>'
        for c, _, name in LANGS
        if has_page(c, "index.html")
    )
    select = (
        '<select class="lang-switch" aria-label="Language" onchange="try{localStorage.setItem(\'wulabel-lang\',this.value)}catch(e){}'
        'location.href=this.options[this.selectedIndex].dataset.href">' + opts + "</select>"
    )
    html = put(html, "lang-switch", select, '<div class="nav-cta">', before=False)
    html = put(html, "lang-css", SWITCH_CSS, "</style>", css=True)
    alts = "".join(
        f'<link rel="alternate" hreflang="{h}" href="{SITE}/{"" if c == "zh" else c + "/"}{page}">'
        for c, h, _ in LANGS
        if has_page(c, page)
    )
    alts += f'<link rel="alternate" hreflang="x-default" href="{SITE}/{page}">'
    html = put(html, "hreflang", alts, "</head>")
    if lang == "zh":
        # 第一次打开中文页面：浏览器不是中文就跳到对应语言（用户在切换框里选过就按选的来）
        avail = json.dumps([c for c in CODES if c != "zh" and has_page(c, page)])
        script = (
            "<script>(function(){try{var a=%s,s=localStorage.getItem('wulabel-lang'),l=s;"
            "if(!l){var n=((navigator.languages&&navigator.languages[0])||navigator.language||'').toLowerCase();"
            "l=n.indexOf('zh')===0?(/hant|tw|hk|mo/.test(n)?'zh-TW':'zh'):n.split('-')[0]}"
            "if(l!=='zh'&&a.indexOf(l)<0)l=l==='zh-TW'?'zh':'en';"
            "if(l!=='zh'&&a.indexOf(l)>=0){var p=location.pathname.split('/').pop()||'index.html';"
            "location.replace(l+'/'+p+location.hash)}}catch(e){}})();</script>"
        ) % avail
        html = put(html, "lang-auto", script, "</head>")
    return html


def undecorate(html: str) -> str:
    """去掉上次生成时加的语言切换、hreflang、自动跳转和样式，原稿按没加过处理"""
    for name in ("lang-switch", "hreflang", "lang-auto"):
        html = re.sub(r"<!--%s-->.*?<!--/%s-->" % (name, name), "", html, flags=re.S)
    return re.sub(r"/\*lang-css\*/.*?/\*/lang-css\*/", "", html, flags=re.S)


def intl(html: str) -> str:
    """其他语言版本：去掉只给中文用户的内容（微信、公众号、知识星球），换成注释里的国际版内容"""
    html = re.sub(r"<!--zh-only-->.*?<!--/zh-only-->\n?", "", html, flags=re.S)
    # 国内用户从 Gitee 发行版下载快，国外用户走 GitHub 发行版（文件名一样）
    html = html.replace("https://gitee.com/xiaowu-iot/wulabel/releases/download/", "https://github.com/xiaowu-iot/wulabel/releases/download/")
    return re.sub(r"<!--intl\n(.*?)intl-->\n?", r"\1", html, flags=re.S)


def build_guide(lang: str) -> bool:
    md = TOOL_REPO / "docs" / "i18n" / lang / "使用教程-详细版.md"
    if not md.exists():
        return False
    out = ROOT / lang / "guide.html"
    if not out.exists():
        shutil.copyfile(ROOT / "guide.html", out)  # 页头页脚模板
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "build-guide.ps1"), "-Md", str(md), "-Out", str(out)],
        check=True,
    )
    return True


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    zh_texts = {p: intl(undecorate((ROOT / p).read_text(encoding="utf-8"))) for p in PAGES}
    keys: dict[str, str] = {}
    for p, t in zh_texts.items():
        if p == "guide.html":
            # 教程正文用整篇译稿，词条只管页头页脚和 build-guide.ps1 模板里写死的几段（标题、目录、配图说明等）
            ps1 = (ROOT / "build-guide.ps1").read_text(encoding="utf-8-sig")
            body0, body1 = t.index('<div class="wrap page">'), t.index("<footer")
            for s0, _, raw in segments(t):
                plain = norm(re.sub(r"<[^>]+>", "", raw))
                if not (body0 <= s0 < body1) or (plain and plain in ps1):
                    keys.setdefault(key_of(raw), p)
            continue
        for _, _, raw in segments(t):
            keys.setdefault(key_of(raw), p)

    if args[:1] == ["--missing"]:
        lang = args[1] if len(args) > 1 else "en"
        d = load(lang)
        miss = {k: "" for k in keys if not d.get(k)}
        (ROOT / "i18n-missing").mkdir(exist_ok=True)
        f = ROOT / "i18n-missing" / f"{lang}.json"
        f.write_text(json.dumps(miss, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{lang}: 缺 {len(miss)} 条 → {f.relative_to(ROOT).as_posix()}")
        return 0

    if args[:1] == ["--check"]:
        bad = False
        for lang in CODES[1:]:
            d = load(lang)
            miss = sum(1 for k in keys if not d.get(k))
            wrong = [k for k, v in d.items() if v and sorted(re.findall(r"<[^>]+>|\{svg\d+\}", k)) != sorted(re.findall(r"<[^>]+>|\{svg\d+\}", v))]
            bad = bad or bool(wrong)
            print(f"{lang}: 词条 {len(keys)}，缺 {miss}，标签对不上 {len(wrong)}")
            for k in wrong[:3]:
                print(f"    {k[:80]}")
        return 1 if bad else 0

    for lang in CODES[1:]:
        if not load(lang) and lang != "en":
            continue
        (ROOT / lang).mkdir(exist_ok=True)
        page = fix_urls(translate(zh_texts["index.html"], lang))
        if lang not in ("zh-TW", "ja"):
            # 没翻译的地方夹在英文之间的中文顿号（如 .deb、.AppImage）换成逗号
            page = re.sub(r"(?<=[!-~])、(?=[!-~])", ", ", page)
        (ROOT / lang / "index.html").write_text(faq_links(page, lang), encoding="utf-8")
        if build_guide(lang):
            g = (ROOT / lang / "guide.html").read_text(encoding="utf-8")
            (ROOT / lang / "guide.html").write_text(faq_links(fix_urls(translate(g, lang)), lang), encoding="utf-8")
    for lang in build_faq.SOURCES:
        shell = undecorate(((ROOT if lang == "zh" else ROOT / lang) / "index.html").read_text(encoding="utf-8"))
        ((ROOT if lang == "zh" else ROOT / lang) / FAQ).write_text(build_faq.build(lang, shell, TOOL_REPO / "docs"), encoding="utf-8")
    for lang in CODES:
        for p in PAGES + [FAQ]:
            f = (ROOT / p) if lang == "zh" else (ROOT / lang / p)
            if f.exists():
                f.write_text(decorate(f.read_text(encoding="utf-8"), lang, p), encoding="utf-8")
    print("已生成：" + "、".join(c for c in CODES if has_page(c, "index.html")))
    return 0


if __name__ == "__main__":
    sys.exit(main())

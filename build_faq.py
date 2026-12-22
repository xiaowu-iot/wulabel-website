"""问题排查页 faq.html：由 Wulabel 仓库的 docs/常见问题.md（中文）、docs/FAQ.en.md（英文）生成。

由 build-i18n.py 调用。页头、页脚、样式取自同语言的 index.html。
只认文档里用到的 Markdown：## 分类、### 问题（下一行 <!-- id: xxx --> 是网页锚点）、- 和 1. 列表、```代码块```、**粗体**、`代码`、链接。
"""

from __future__ import annotations

import html
import re
from pathlib import Path

SOURCES = {"zh": "常见问题.md", "en": "FAQ.en.md"}
TEXT = {
    "zh": {
        "title": "常见问题和解决办法 — Wulabel",
        "desc": "Wulabel 用户实际反馈过的问题和解决办法：训练环境检查失败、DLL load failed、CUDA error、内存不够、拒绝访问、RTSP 超时、推理服务包设置等。",
        "kicker": "问题排查",
        "h1": "常见问题和解决办法",
        "lead": "都是用户实际反馈过的问题，写了现象、原因、解决办法和修复版本。大部分升级到最新版就好了。",
        "ph": "输入报错里的关键词，比如 CUDA、DLL、拒绝访问",
        "none": "没有找到。换个关键词试试，或者看页面最后的「怎么反馈」。",
        "skip": ["English", "在线版"],
    },
    "en": {
        "title": "FAQ and troubleshooting — Wulabel",
        "desc": "Problems reported by Wulabel users and how to fix them: environment check failed, DLL load failed, CUDA error, not enough memory, access denied, RTSP timeout, inference service settings and more.",
        "kicker": "Troubleshooting",
        "h1": "FAQ and troubleshooting",
        "lead": "Problems reported by real users, with the symptom, cause, fix and the version that contains it. Most are solved by the latest version.",
        "ph": "Search an error keyword, e.g. CUDA, DLL, access denied",
        "none": "Nothing found. Try another keyword, or see “How to report a problem” at the end.",
        "skip": ["简体中文", "Online version"],
    },
}
CSS = """
  /* faq page */
  .faq-page{max-width:860px;padding-top:48px;padding-bottom:72px}
  .faq-page h1{font-size:32px;margin:12px 0 10px}
  .faq-page h2{font-size:21px;margin:40px 0 14px}
  .faq-page .lead{color:var(--text-soft);margin:0 0 22px}
  .faq-search{width:100%;height:46px;padding:0 16px;border:1px solid var(--border);border-radius:12px;background:var(--bg-card);color:var(--text);font-size:16px}
  .faq-search:focus{outline:2px solid var(--brand);outline-offset:1px}
  .faq-page details{scroll-margin-top:84px}
  .faq-page .a{color:var(--text-soft);font-size:15px;padding-bottom:12px;overflow-wrap:anywhere}
  .faq-page .a p,.faq details .a p{margin:0 0 12px}
  .faq-page .a ol,.faq-page .a ul{margin:0 0 14px;padding-left:22px}
  .faq-page .a li{margin:4px 0}
  .faq-page .a strong{color:var(--text)}
  .faq-page pre{margin:0 0 14px;padding:14px 16px;border:1px solid var(--border);border-radius:10px;background:var(--bg-soft);overflow-x:auto;font-size:13.5px;line-height:1.6}
  .faq-page code{font-family:ui-monospace,Consolas,Menlo,monospace;font-size:.92em}
  .faq-page :not(pre)>code{padding:1px 6px;border-radius:6px;background:var(--bg-soft)}
  .faq-none{display:none;color:var(--text-soft);margin-top:24px}
"""
JS = """<script>
(function(){
  var q=document.getElementById('faq-q'),none=document.getElementById('faq-none');
  var secs=[].slice.call(document.querySelectorAll('.faq-sec'));
  q.addEventListener('input',function(){
    var w=q.value.trim().toLowerCase().split(/\\s+/).filter(Boolean),hit=0;
    secs.forEach(function(s){
      var n=0;
      [].forEach.call(s.querySelectorAll('details'),function(d){
        var t=d.textContent.toLowerCase(),ok=w.every(function(x){return t.indexOf(x)>=0});
        d.style.display=ok?'':'none'; if(ok)n++;
      });
      s.style.display=n?'':'none'; hit+=n;
    });
    none.style.display=hit?'none':'block';
  });
  function openHash(){var d=location.hash&&document.getElementById(decodeURIComponent(location.hash.slice(1)));if(d&&d.tagName==='DETAILS'){d.open=true;d.scrollIntoView()}}
  window.addEventListener('hashchange',openHash); openHash();
  [].forEach.call(document.querySelectorAll('.faq-sec details'),function(d){d.addEventListener('toggle',function(){if(d.open&&d.id&&history.replaceState)history.replaceState(null,'','#'+d.id)})});
})();
</script>
"""


def slug(title: str) -> str:
    """GitHub 的标题锚点：转小写，去掉标点，空格换成 -"""
    return re.sub(r"[^\w\- ]", "", title.strip().lower()).replace(" ", "-")


def inline(s: str, links: dict[str, str]) -> str:
    codes: list[str] = []

    def keep(m):
        codes.append("<code>" + html.escape(m.group(1), quote=False) + "</code>")
        return f"\0{len(codes) - 1}\0"

    s = html.escape(re.sub(r"`([^`]+)`", keep, s), quote=False)

    def link(m):
        text, url = m.group(1), m.group(2)
        if url.startswith("http"):
            return f'<a href="{url}" target="_blank" rel="noopener">{text}</a>'
        if url.startswith("#"):
            if url[1:] not in links:
                raise ValueError(f"文档里的链接找不到对应标题：{url}")
            return f'<a href="#{links[url[1:]]}">{text}</a>'
        return text

    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    return re.sub("\0(\\d+)\0", lambda m: codes[int(m.group(1))], s)


def blocks(lines: list[str], links: dict[str, str]) -> str:
    out: list[str] = []
    i, tag = 0, None

    def close():
        nonlocal tag
        if tag:
            out.append(f"</{tag}>")
            tag = None

    while i < len(lines):
        ln = lines[i]
        if ln.startswith("```"):
            close()
            j = lines.index("```", i + 1)
            out.append("<pre><code>" + html.escape("\n".join(lines[i + 1 : j]), quote=False) + "</code></pre>")
            i = j + 1
            continue
        m = re.match(r"(?:(\d+)\.|-) (.+)", ln)
        if m:
            want = "ol" if m.group(1) else "ul"
            if tag != want:
                close()
                # 代码块把编号列表断开时，接着原来的编号
                start = f' start="{m.group(1)}"' if m.group(1) and m.group(1) != "1" else ""
                out.append(f"<{want}{start}>")
                tag = want
            out.append("<li>" + inline(m.group(2), links) + "</li>")
        elif ln.strip():
            close()
            out.append("<p>" + inline(ln.strip(), links) + "</p>")
        i += 1
    close()
    return "\n".join(out)


def parse(md: str):
    """[(分类, [(id, 问题, 正文行)], 没有问题的正文行)]"""
    secs, cur, item = [], None, None
    for ln in md.splitlines():
        if ln.startswith("## "):
            cur, item = (ln[3:].strip(), [], []), None
            secs.append(cur)
        elif ln.startswith("### ") and cur:
            item = ["", ln[4:].strip(), []]
            cur[1].append(item)
        elif item and (m := re.fullmatch(r"<!-- id: ([\w-]+) -->", ln)):
            item[0] = m.group(1)
        elif cur:
            (item[2] if item else cur[2]).append(ln)
    return secs


def build(lang: str, shell: str, docs: Path) -> str:
    """shell：同语言首页的 HTML（没加语言切换的）；docs：Wulabel 仓库的 docs 目录"""
    t = TEXT[lang]
    secs = parse((docs / SOURCES[lang]).read_text(encoding="utf-8"))
    links = {}
    for i, (name, items, _) in enumerate(secs):
        links[slug(name)] = f"s{i + 1}"
        for id_, title, _ in items:
            if not id_:
                raise ValueError(f"问题缺少 id：{title}")
            links[slug(title)] = id_
    body = []
    for i, (name, items, rest) in enumerate(secs):
        cls = ' class="faq-sec"' if items else ""
        body.append(f'<section{cls} id="s{i + 1}" style="padding:0">\n<h2>{html.escape(name)}</h2>')
        for id_, title, lines in items:
            body.append(f'<details id="{id_}"><summary>{inline(title, links)}</summary><div class="a">\n{blocks(lines, links)}\n</div></details>')
        if not items:
            body.append('<div class="a">' + blocks(rest, links) + "</div>")
        body.append("</section>")
    main = (
        f'<main id="top">\n<div class="wrap faq faq-page">\n<div class="kicker">{t["kicker"]}</div>\n<h1>{t["h1"]}</h1>\n<p class="lead">{t["lead"]}</p>\n'
        f'<input class="faq-search" id="faq-q" type="search" placeholder="{t["ph"]}" aria-label="{t["ph"]}">\n<p class="faq-none" id="faq-none">{t["none"]}</p>\n'
        + "\n".join(body)
        + "\n</div>\n</main>\n"
        + JS
    )
    a, b = shell.index("<main"), shell.index("</main>") + len("</main>")
    page = shell[:a] + main + shell[b:]
    head, tail = page[: page.index("</head>")], page[page.index("</head>") :]
    head = re.sub(r"<title>.*?</title>", f'<title>{t["title"]}</title>', head, flags=re.S)
    head = re.sub(r'(<meta name="description" content=")[^"]*', lambda m: m.group(1) + t["desc"], head)
    head = re.sub(r'(<meta property="og:title" content=")[^"]*', lambda m: m.group(1) + t["title"], head)
    head = re.sub(r'(<meta property="og:description" content=")[^"]*', lambda m: m.group(1) + t["desc"], head)
    head = head.replace("</style>", CSS + "</style>", 1)
    # 页头页脚里的页内链接指回首页
    for part in ("#why", "#features", "#download", "#faq", "#contact"):
        tail = tail.replace(f'href="{part}"', f'href="index.html{part}"')
    return head + tail.replace('<a class="logo" href="#top">', '<a class="logo" href="index.html">')

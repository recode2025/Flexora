"""Build both languages of the Pages guide and optionally export the GitHub Wiki."""

import argparse
from pathlib import Path
import re
import tomllib

from markdown import Markdown

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads(
    (ROOT / "nedo_cloth/blender_manifest.toml").read_text(encoding="utf8")
)["version"]
SITE = "https://recode2025.github.io/Flexora/"
REPO = "https://github.com/recode2025/Flexora"
PAGES = {
    "Home": ("User guide", "使用指南"),
    "First-bake": ("Install and bake", "安装与首次烘焙"),
    "Arch-tear": ("Two dowels and a rim pull", "双棒撕裂与指尖挑起"),
    "Panel": ("Panel and shortcuts", "面板与按键"),
    "Recipes": ("Simulation recipes", "按效果选模拟方式"),
    "WhiteStocking-MIZI": ("MIZI walkthrough", "MIZI 白丝袜实作"),
    "Troubleshooting": ("Troubleshooting", "常见问题"),
}
LANGS = ("en", "zh")
LOCAL_PAGE = re.compile(r"\]\(([\w-]+)\.md\)")


def stem(key, lang):
    return key + ("-zh" if lang == "zh" else "")


def filename(key, lang):
    return stem("index" if key == "Home" else key, lang) + ".html"


def canonical(key, lang):
    name = filename(key, lang)
    return SITE + "wiki/" + ("" if name == "index.html" else name)


def source(key, lang):
    path = ROOT / "wiki" / (stem(key, lang) + ".md")
    text = path.read_text(encoding="utf8")
    _, nav, _ = text.split("\n\n", 2)
    other = stem(key, "en" if lang == "zh" else "zh")
    if not nav.startswith(f"[{'English' if lang == 'zh' else '简体中文'}]({other}.md)"):
        raise ValueError(
            f"{path.name} needs a link to its translation in the first navigation row"
        )
    links = LOCAL_PAGE.findall(text)
    valid = {stem(page, lang) for page in PAGES}
    if links[0] != other or not set(links[1:]) <= valid:
        raise ValueError(f"Check internal links and languages in {path.name}")
    return text


def github_page(text):
    # GitHub Wiki names are extensionless. Its repository has no media folder.
    text = LOCAL_PAGE.sub(lambda m: f"]({REPO}/wiki/{m[1]})", text)
    return text.replace("](../docs/media/", f"]({SITE}media/")


def sidebar():
    lines = ["| English | 简体中文 |", "| --- | --- |"]
    for key, titles in PAGES.items():
        links = [
            f"[{title}]({REPO}/wiki/{stem(key, lang)})"
            for title, lang in zip(titles, LANGS)
        ]
        lines.append("| " + " | ".join(links) + " |")
    return "\n".join(lines) + "\n"


def build(key, lang, text):
    zh = lang == "zh"
    other = "en" if zh else "zh"
    switch = "English" if zh else "简体中文"
    # Replace the Markdown navigation row with the web header and article list.
    heading, _, article = text.split("\n\n", 2)
    text = (heading + "\n\n" + article).replace("../docs/media/", "../media/")
    menu = []
    for page, titles in PAGES.items():
        link = filename(page, lang)
        text = text.replace(f"]({stem(page, lang)}.md)", f"]({link})")
        attr = ' aria-current="page"' if page == key else ""
        menu.append(f'<a href="{link}"{attr}>{titles[zh]}</a>')
    md = Markdown(
        extensions=["tables", "fenced_code", "sane_lists", "toc"],
        extension_configs={
            "toc": {"toc_depth": "2", "slugify": lambda s, sep: "section"}
        },
    )
    body = md.convert(text)
    body = body.replace("<table>", '<div class="table" tabindex="0"><table>').replace(
        "</table>", "</table></div>"
    )
    zoom = "查看面板原图" if zh else "Open full-size screenshot"
    body = re.sub(
        r'<img ([^>]*src="(\.\./media/(?:(?:mizi-panel|first-swatch|first-bake)(?:-en)?|runtime-(?:en|zh))\.png)"[^>]*)/>',
        rf'<a href="\2" aria-label="{zoom}"><img \1/></a>',
        body,
    )
    body = body.replace(SITE + "?scene=", SITE + f"?v={VERSION}&amp;scene=")
    body = re.sub(
        r'((?:src|href)="(?:\.\./|' + re.escape(SITE) + r')media/mizi[\w.-]*)(?=")',
        rf"\1?v={VERSION}",
        body,
    )
    idx = list(PAGES).index(key)
    next_page = list(PAGES)[(idx + 1) % len(PAGES)]
    title = PAGES[key][zh]
    description = (
        f"Flexora {VERSION} 中文指南 · {title}。在 Blender 中模拟抓握、撕裂与针织物抽丝。"
        if zh
        else f"{title} for Flexora {VERSION}. Learn to animate grips, tear cloth and unravel knitwear in Blender."
    )
    return f"""<!doctype html>
<html lang="{"zh-CN" if zh else "en"}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · Flexora Wiki</title>
<link rel="canonical" href="{canonical(key, lang)}">
<link rel="alternate" hreflang="en" href="{canonical(key, "en")}">
<link rel="alternate" hreflang="zh-CN" href="{canonical(key, "zh")}">
<link rel="alternate" hreflang="x-default" href="{canonical(key, "en")}">
<link rel="stylesheet" href="wiki.css?v=2">
<script defer src="wiki.js?v=1"></script>
<meta name="description" content="{description}">
</head>
<body>
<header><nav aria-label="{"项目" if zh else "Project"}">
<a class="brand" href="{filename("Home", lang)}">Flexora <span>Wiki</span></a>
<a href="../?v={VERSION}&amp;lang={lang}">{"看演示" if zh else "Demos"}</a>
<a href="{REPO}/wiki/{stem(key, lang)}">GitHub</a>
<a id="language" lang="{"en" if zh else "zh-CN"}" hreflang="{"en" if zh else "zh-CN"}" href="{filename(key, other)}">{switch}</a>
</nav></header>
<div class="layout">
<aside>
<nav aria-label="{"指南" if zh else "Guides"}">{"".join(menu)}</nav>
<details open><summary>{"本页目录" if zh else "On this page"}</summary>{md.toc}</details>
</aside>
<main>
<article>{body}</article>
<footer><a href="{REPO}/blob/main/wiki/{stem(key, lang)}.md">{"查看 Markdown" if zh else "View source"}</a>
<a href="{filename(next_page, lang)}">{PAGES[next_page][zh]} →</a></footer>
</main>
</div>
</body></html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--github-dir",
        type=Path,
        help="Also export Markdown into a separate Wiki checkout",
    )
    args = parser.parse_args()
    output = ROOT / "docs" / "wiki"
    output.mkdir(exist_ok=True)
    if args.github_dir:
        if args.github_dir.resolve() == (ROOT / "wiki").resolve():
            parser.error(
                "Export into a separate directory to keep the Wiki sources intact"
            )
        args.github_dir.mkdir(parents=True, exist_ok=True)
    for page in PAGES:
        for lang in LANGS:
            text = source(page, lang)
            (output / filename(page, lang)).write_text(
                build(page, lang, text), encoding="utf8", newline="\n"
            )
            if args.github_dir:
                (args.github_dir / (stem(page, lang) + ".md")).write_text(
                    github_page(text), encoding="utf8", newline="\n"
                )
    if args.github_dir:
        (args.github_dir / "_Sidebar.md").write_text(
            sidebar(), encoding="utf8", newline="\n"
        )


if __name__ == "__main__":
    main()

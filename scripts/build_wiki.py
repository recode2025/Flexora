"""Build the GitHub Pages copy of wiki/*.md with Python-Markdown 3.10."""

from pathlib import Path
import re
import tomllib

from markdown import Markdown

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "nedo_cloth/blender_manifest.toml").read_text(encoding="utf8"))["version"]
SITE = "https://recode2025.github.io/Flexora/"
REPO = "https://github.com/recode2025/Flexora"
PAGES = {
    "Home": "使用指南",
    "First-bake": "安装与首次烘焙",
    "Arch-tear": "双棒撕裂与指尖挑起",
    "Panel": "面板与按键",
    "Recipes": "按效果选模拟方式",
    "WhiteStocking-MIZI": "MIZI 白丝袜实作",
    "Troubleshooting": "常见问题",
}


def filename(key):
    return "index.html" if key == "Home" else key + ".html"


def build(key):
    text = (ROOT / "wiki" / (key + ".md")).read_text(encoding="utf8")
    # The web edition has its own navigation in place of the Markdown link row.
    if text.splitlines()[2].startswith("[Wiki 首页]"):
        text = text.replace(text.splitlines()[2] + "\n", "", 1)
    text = text.replace("../docs/media/", "../media/")
    menu = []
    for page, title in PAGES.items():
        text = text.replace(f"]({page}.md)", f"]({filename(page)})")
        attr = ' aria-current="page"' if page == key else ""
        menu.append(f'<a href="{filename(page)}"{attr}>{title}</a>')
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
    body = re.sub(
        r'<img ([^>]*src="(\.\./media/(?:mizi-panel|first-swatch|first-bake)\.png)"[^>]*)/>',
        r'<a href="\2" aria-label="查看面板原图"><img \1/></a>',
        body,
    )
    # The player links and rendered examples must use the same cache keys as the homepage.
    body = body.replace(SITE + "?scene=", SITE + f"?v={VERSION}&amp;scene=")
    body = re.sub(
        r'((?:src|href)="(?:\.\./|' + re.escape(SITE) + r')media/mizi[\w.-]*)(?=")',
        rf'\1?v={VERSION}',
        body,
    )
    idx = list(PAGES).index(key)
    next_page = list(PAGES)[(idx + 1) % len(PAGES)]
    canonical = SITE + "wiki/" + (filename(key) if key != "Home" else "")
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{PAGES[key]} · Flexora Wiki</title>
<link rel="canonical" href="{canonical}">
<link rel="stylesheet" href="wiki.css">
<meta name="description" content="Flexora {VERSION} 中文指南 · {PAGES[key]}。在 Blender 中模拟抓握、撕裂与针织物抽丝。">
</head>
<body>
<header><nav aria-label="项目">
<a class="brand" href="index.html">Flexora <span>Wiki</span></a>
<a href="../?v={VERSION}&amp;lang=zh">看演示</a><a href="{REPO}">GitHub</a>
</nav></header>
<div class="layout">
<aside>
<nav aria-label="指南">{"".join(menu)}</nav>
<details open><summary>本页目录</summary>{md.toc}</details>
</aside>
<main>
<article>{body}</article>
<footer><a href="{REPO}/blob/main/wiki/{key}.md">查看 Markdown</a>
<a href="{filename(next_page)}">{PAGES[next_page]} →</a></footer>
</main>
</div>
</body></html>
"""


if __name__ == "__main__":
    output = ROOT / "docs" / "wiki"
    output.mkdir(exist_ok=True)
    for page in PAGES:
        (output / filename(page)).write_text(build(page), encoding="utf8", newline="\n")

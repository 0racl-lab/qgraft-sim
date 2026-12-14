#!/usr/bin/env python3
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 0racl-lab
"""
build_static.py - turn the design pages in site/market and site/app into a plain static site.

    python3 export_market.py          # simulate, write reports/market.json
    python3 site/build_portal.py      # market pages from that snapshot
    python3 site/build_static.py      # -> _site/ (index.html, market/, app/, dc-lite.js)

Each page becomes ordinary HTML: its markup sits in a <template>, and dc-lite.js fills in
the values, repeats and conditions from the page's own Component class and re-renders
when you click. No build tools, no server code: any static host works.
"""
import html
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site")
OUT = os.path.join(ROOT, sys.argv[1] if len(sys.argv) > 1 else "_site")
SECTIONS = {"market": "QGraft Market", "app": "QGraft"}


def out_name(fn):
    base = fn[:-len(".dc.html")]
    return "index.html" if base == "Main" else base.lower() + ".html"


def convert(src, names):
    s = open(src, encoding="utf-8").read()
    title = re.search(r"<title>(.*?)</title>", s, re.S).group(1)
    helmet = re.search(r"<helmet>(.*?)</helmet>", s, re.S).group(1).strip()
    body = re.search(r"<x-dc>(.*?)</x-dc>", s, re.S).group(1)
    body = re.sub(r"<helmet>.*?</helmet>", "", body, flags=re.S).strip()
    code = re.search(r"<script[^>]*data-dc-script[^>]*>(.*?)</script>", s, re.S).group(1).strip()
    # tables can't hold unknown elements, but they can hold <template>
    body = re.sub(r"<sc-(for|if)\b", r'<template data-sc="\1"', body)
    body = re.sub(r"</sc-(for|if)>", "</template>", body)
    for old, new in names.items():
        body = body.replace(f'href="{old}"', f'href="{new}"')
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
{helmet}
</head>
<body>
<div id="dc-root"></div>
<template id="dc-tpl">
{body}
</template>
<noscript><p style="font-family: system-ui, sans-serif; padding: 24px">This page needs JavaScript to show its data.</p></noscript>
<script src="../dc-lite.js"></script>
<script>
{code}
dcStart(Component);
</script>
</body>
</html>
"""


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    shutil.copy(os.path.join(SITE, "dc-lite.js"), OUT)
    for sec in SECTIONS:
        src_dir = os.path.join(SITE, sec)
        files = sorted(f for f in os.listdir(src_dir) if f.endswith(".dc.html"))
        names = {f: out_name(f) for f in files}
        os.makedirs(os.path.join(OUT, sec))
        for f in files:
            with open(os.path.join(OUT, sec, names[f]), "w", encoding="utf-8") as o:
                o.write(convert(os.path.join(src_dir, f), names))
        print(f"{sec}: {len(files)} pages")
    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as o:
        o.write(INDEX)
    open(os.path.join(OUT, ".nojekyll"), "w").close()
    print("wrote", OUT)


INDEX = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>QGraft mockups</title>
<style>
body{margin:0;font-family:system-ui,-apple-system,Segoe UI,sans-serif;background:#F6F5F1;color:#15171C}
main{max-width:860px;margin:0 auto;padding:64px 24px}
h1{font-size:40px;margin:0 0 12px}
p{font-size:17px;line-height:1.55;color:#3E4250}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(300px,100%),1fr));gap:16px;margin-top:28px}
a.card{display:block;background:#fff;border:1px solid #E2E0D8;border-radius:16px;padding:24px;color:inherit;text-decoration:none}
a.card:hover{border-color:#2D54D8}
a.card strong{font-size:20px}
small{color:#5B6070}
</style>
</head>
<body>
<main>
<h1>QGraft mockups</h1>
<p>Front-end mockups for QGraft, a Qubic-native AI specialist for smart contracts, with verified answers. The numbers come from
<a href="https://github.com/0racl-lab/qgraft-sim">qgraft-sim</a>, rebuilt each time the simulation runs; pages say where data is a placeholder.</p>
<div class="grid">
<a class="card" href="app/"><strong>QGraft</strong><p>For Qubic developers and computors: write and fix QPI, review proposals, audit contracts, ask the docs.</p></a>
<a class="card" href="market/"><strong>QGraft Market</strong><p>For the people who run it: nodes, GPU rentals, lineages, training, tests and checks.</p></a>
</div>
<p><small>Mockups only. Nothing here connects to Qubic or moves QU. By 0racl-lab.</small></p>
</main>
</body>
</html>
"""

if __name__ == "__main__":
    main()

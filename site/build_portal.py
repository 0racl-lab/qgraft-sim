#!/usr/bin/env python3
"""Builds the QGraft Market portal pages (operator side) from reports/market.json.

Run from the repo root after export_market.py; writes site/market/*.dc.html,
which build_static.py turns into plain HTML.
"""
import json, re, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "site", "market")
D = json.load(open(os.path.join(ROOT, "reports", "market.json")))
E = D["economics"]
CHAT_URL = "../app/"
EPOCH = E["epoch"]

NAV = [("Main.dc.html", "Overview"), ("Nodes.dc.html", "Nodes"), ("GPUs.dc.html", "GPU rentals"),
       ("Lineages.dc.html", "Lineages"), ("Training.dc.html", "Training"), ("Tests.dc.html", "Tests"),
       ("Checks.dc.html", "Checks &amp; money")]


def fmt(n):
    return f"{n:,}"


def nav_html(active):
    items = "\n".join(
        f'<a href="{h}"{" style=\"background: #ECEAE3\"" if h == active else ""}>{t}</a>' for h, t in NAV)
    return f'''<header style="border-bottom: 1px solid #E2E0D8; background: #FFFFFF">
<div style="max-width: 1240px; margin: 0 auto; padding: 14px 32px; display: flex; flex-wrap: wrap; align-items: center; gap: 16px">
<a href="Main.dc.html" style="display: flex; align-items: center; gap: 10px; text-decoration: none; color: #15171C">
<svg width="28" height="28" viewBox="0 0 28 28" aria-hidden="true"><rect x="2" y="2" width="24" height="24" rx="7" fill="#2D54D8"></rect><path d="M9 14h10M14 9v10" stroke="#FFFFFF" stroke-width="2.4" stroke-linecap="round"></path></svg>
<span style="font-family: 'Space Grotesk', sans-serif; font-weight: 700; font-size: 20px">QGraft <span style="font-weight: 500; color: #5B6070">Market</span></span>
</a>
<nav class="nav" aria-label="Main" style="display: flex; flex-wrap: wrap; gap: 2px; font-size: 15px; font-weight: 500">
{items}
</nav>
<div style="margin-left: auto; display: flex; flex-wrap: wrap; align-items: center; gap: 14px; font-size: 14px; color: #5B6070">
<a href="{CHAT_URL}" style="font-weight: 600; text-decoration: none">QGraft app ↗</a>
<span>Qubic · epoch {EPOCH} · simulated</span>
</div>
</div>
</header>'''


STYLE = '''<style>
body{margin:0;background:#F6F5F1}
a{color:#2D54D8}a:hover{color:#1E3CA6}
.nav a{color:#15171C;text-decoration:none;padding:10px 12px;border-radius:8px}
.nav a:hover{background:#ECEAE3;color:#15171C}
.btn{display:inline-flex;align-items:center;justify-content:center;min-height:44px;padding:0 20px;border-radius:10px;font-weight:600;text-decoration:none}
.chip{min-height:40px;padding:0 14px;border-radius:999px;border:1px solid #D5D2C8;font:inherit;font-size:14px;font-weight:600;cursor:pointer}
.card{background:#FFFFFF;border:1px solid #E2E0D8;border-radius:16px;padding:24px;min-width:0}
.h2{margin:0;font-family:'Space Grotesk',sans-serif;font-size:22px}
.muted{color:#5B6070}
.t{border-collapse:separate;border-spacing:0;overflow:clip;width:100%;min-width:900px;font-size:14px}
.t th,.t td{padding:12px 14px;border-bottom:1px solid #ECEAE3;text-align:left;vertical-align:middle}
.t thead th{background:#F6F5F1;font-size:12px;font-weight:600;color:#5B6070;letter-spacing:0.03em;text-transform:uppercase}
.t tbody tr:last-child th,.t tbody tr:last-child td{border-bottom:0}
.num,.t .num{text-align:right;font-variant-numeric:tabular-nums}
.t td{white-space:nowrap}
.pill{display:inline-block;padding:3px 9px;border-radius:999px;font-size:12px;font-weight:600;white-space:nowrap}
</style>'''

PILL = {"green": ("#E1F2EF", "#0D5F55"), "blue": ("#E8EDFC", "#2343B8"), "amber": ("#FBEDE3", "#8A3D12"),
        "grey": ("#F0EEE7", "#3E4250"), "red": ("#FBE4E4", "#9B1C1C")}


def pill(text, c="grey"):
    bg, fg = PILL[c]
    return f'<span class="pill" style="background: {bg}; color: {fg}">{text}</span>'


def page(fname, title, h, body, script="return {};", active=None):
    html = f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{title}</title>
<script src="./support.js"></script>
</head>
<body>
<x-dc>
<helmet>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&amp;family=Space+Grotesk:wght@500;600;700&amp;display=swap" rel="stylesheet">
{STYLE}
</helmet>
<div style="min-height: 100vh; font-family: Inter, system-ui, sans-serif; color: #15171C; background: #F6F5F1">
{nav_html(active or fname)}
<main style="max-width: 1240px; margin: 0 auto; padding: 48px 32px 72px; display: flex; flex-direction: column; gap: 32px">
{body}
</main>
</div>
</x-dc>
<script type="text/x-dc" data-dc-script data-props='{{"$preview":{{"width":1440,"height":{h}}}}}'>
class Component extends DCLogic {{
renderVals() {{
{script}
}}
}}
</script>
</body>
</html>
'''
    open(os.path.join(P, fname), "w").write(html)


def title_block(kicker, h1, lead, actions=""):
    return f'''<section style="display: flex; flex-wrap: wrap; gap: 24px; align-items: flex-end; justify-content: space-between">
<div style="flex: 1 1 600px; min-width: 0">
<p style="margin: 0 0 10px; font-size: 14px; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: #2D54D8">{kicker}</p>
<h1 style="margin: 0; font-family: 'Space Grotesk', sans-serif; font-size: 44px; line-height: 1.08; letter-spacing: -0.02em">{h1}</h1>
<p style="margin: 14px 0 0; max-width: 680px; font-size: 17px; line-height: 1.55; color: #3E4250">{lead}</p>
</div>
<div style="display: flex; gap: 12px; flex-wrap: wrap">{actions}</div>
</section>'''


def banner(text):
    return f'''<div role="note" style="display: flex; gap: 12px; align-items: flex-start; padding: 14px 18px; border-radius: 12px; background: #FFF6E5; border: 1px solid #F1D9A6; font-size: 14px; line-height: 1.5; color: #5C3D06">
<strong style="white-space: nowrap">Placeholder data</strong><span>{text}</span></div>'''


def tiles(items, minw=220):
    cells = "\n".join(f'''<div class="card" style="padding: 20px 22px">
<div style="font-family: 'Space Grotesk', sans-serif; font-size: 30px; font-weight: 600">{v}</div>
<div style="margin-top: 4px; font-size: 14px; line-height: 1.45; color: #5B6070">{l}</div></div>''' for v, l in items)
    return f'<section style="display: grid; grid-template-columns: repeat(auto-fit, minmax(min({minw}px, 100%), 1fr)); gap: 16px">\n{cells}\n</section>'


def table(cols, rows_html, minw=900, label=""):
    th = "".join(f'<th scope="col"{" class=\"num\"" if c.startswith(">") else ""}>{c.lstrip(">")}</th>' for c in cols)
    return f'''<div style="overflow-x: auto; border: 1px solid #E2E0D8; border-radius: 14px; background: #FFFFFF"{f' aria-label="{label}"' if label else ""}>
<table class="t" style="min-width: {minw}px"><thead><tr>{th}</tr></thead><tbody>
{rows_html}
</tbody></table></div>'''


def chips(listname, n):
    return f'''<div style="display: flex; flex-wrap: wrap; gap: 8px">
<sc-for list="{{{{ {listname} }}}}" as="f" hint-placeholder-count="{n}">
<button type="button" class="chip" onClick="{{{{ f.go }}}}" aria-pressed="{{{{ f.on }}}}" style="background: {{{{ f.bg }}}}; color: {{{{ f.fg }}}}; border-color: {{{{ f.bd }}}}">{{{{ f.label }}}}</button>
</sc-for></div>'''


CHIP_JS = '''const mkChips = (labels, cur, key) => labels.map(l => ({label: l, on: String(l === cur),
  bg: l === cur ? '#15171C' : '#FFFFFF', fg: l === cur ? '#FFFFFF' : '#15171C', bd: l === cur ? '#15171C' : '#D5D2C8',
  go: () => this.setState({[key]: l})}));'''

# ------------------------------------------------------------------ data
models = {m["name"]: m for m in D["models"]}
active_nodes = [n for n in D["nodes"] if n["status"] == "active"]
lin = D["lineages"][0]
evo = D["evolution"]
roy = D["royalties"]
subs = [(e["epoch"], s) for e in evo for s in e["entries"]]
rejected = sum(1 for _, s in subs if s["result"].startswith("rejected"))
gains = [(e["epoch"], round(e["championAfter"] - e["championBefore"], 1), e) for e in evo]
open_sessions = sum(m["openSessions"] for m in D["models"])
slashed = sum(1 for c in D["recentChecks"] if c["status"] == "cheater slashed")

# ------------------------------------------------------------------ Main (overview)
def demand_row(m, size):
    per = m["openSessions"] / m["hosts"]
    roy_txt = f'{m["creatorRoyaltyPct"]:g}%' + (" + lineage" if m["name"] == lin["model"] else "")
    return (f'<tr><th scope="row" style="font-weight: 600">{m["name"]}</th><td>{size}</td>'
            f'<td class="num">{m["hosts"]}</td><td class="num">{m["openSessions"]}</td>'
            f'<td class="num" style="font-weight: 600">{per:.1f}</td>'
            f'<td class="num">{fmt(m["askMin"])}–{fmt(m["askMax"])}</td><td class="num">{roy_txt}</td>'
            f'<td>{pill("All shards confirmed", "green")}</td>'
            f'<td><a href="Register.dc.html" style="font-weight: 600">Host it</a></td></tr>')

roles = [
    ("Host models", "Nodes.dc.html", "Serve the Qubic specialist on a CPU node: coding sessions, proposal reviews, docs answers. Set your own price per model.",
     "60% of every fee you serve, plus peer-check rewards", "Bond 100M QU"),
    ("Rent out GPUs", "GPUs.dc.html", "List idle GPUs by the hour. An hourly matrix challenge proves the machine is real.",
     "Rent per passed hour; 2% of rent burned", "Bond 100M + 50M per machine"),
    ("Evolve lineages", "Lineages.dc.html", "Search tiny seed lists that make a live model better on hidden tests.",
     "Royalties every time your seeds answer", "1M QU deposit per entry"),
    ("Curate and train", "Training.dc.html", "Pin open code and the Qubic corpus, run Prep jobs, train the one-off base checkpoints.",
     "Dataset bounties, milestone escrow, base-model royalties", "Per job or milestone"),
    ("Write tests, test", "Tests.dc.html", "Publish QPI task generators, curate bug patterns, run the pilot harness.",
     "Paid each epoch your generator is used", "Bond and a vote"),
    ("Check others", "Checks.dc.html", "Re-run other nodes' answers. Catch a cheat and share its slash.",
     "Peer-check fees; half the leftover slash", "Any active node"),
]
role_cards = "\n".join(f'''<a href="{h}" class="card" style="display: flex; flex-direction: column; gap: 10px; text-decoration: none; color: #15171C">
<div style="display: flex; justify-content: space-between; align-items: baseline; gap: 8px"><h3 style="margin: 0; font-family: 'Space Grotesk', sans-serif; font-size: 20px">{t}</h3><span aria-hidden="true" style="color: #2D54D8; font-weight: 700">→</span></div>
<p style="margin: 0; font-size: 15px; line-height: 1.5; color: #3E4250">{d}</p>
<div style="margin-top: auto; padding-top: 10px; border-top: 1px solid #ECEAE3; font-size: 13px; line-height: 1.5"><strong>Earn:</strong> {earn}<br><span class="muted">Stake: {stake}</span></div>
</a>''' for t, h, d, earn, stake in roles)

last = evo[-1]
feed = [
    (f"Epoch {last['epoch']}", f"{last['grafted']} grafted {[s for s in last['entries'] if s['result']=='grafted'][0]['seeds']} seeds onto lineage 0: champion {last['championBefore']}% → {last['championAfter']}%", "blue", "Lineage"),
    ("Check #87", "op-amber-n1 gave a wrong answer on qg-ternary-demo; caught by op-cedar-n1, bond slashed", "red", "Slash"),
    ("Routing", "guardian-big reached the 30% session cap; new sessions go to other operators", "amber", "Cap"),
    ("Nodes", "op-cedar-n1 and guardian-big-n6 left; their bonds went back to their operator accounts", "grey", "Exit"),
    ("Royalties", f"{fmt(roy['paid']['miner-1'])} QU to miner-1 and {fmt(roy['paid']['miner-0'])} QU to miner-0 from lineage 0's royalty pool", "green", "Paid"),
]
feed_html = "\n".join(f'''<li style="display: flex; gap: 14px; align-items: flex-start; padding: 14px 0; border-bottom: 1px solid #ECEAE3">
<span style="flex: 0 0 64px">{pill(tag, c)}</span>
<div style="min-width: 0"><div style="font-size: 13px; font-weight: 600" class="muted">{w}</div><div style="font-size: 15px; line-height: 1.45">{t}</div></div></li>''' for w, t, c, tag in feed)

m2, mt = models["stand-in-2b"], models["qg-ternary-demo"]
main_body = f'''{title_block("QGraft Market · for the people who run it",
  "Run the network<br>behind the answers.",
  "Developers and computors pay per answer in the QGraft app: QPI code, proposal reviews, audits and docs. This is the other side: nodes that host models, GPU owners who rent out hours, miners who evolve lineages, curators and trainers who build the base model, and test writers who decide what “better” means.",
  '<a class="btn" href="Register.dc.html" style="background: #2D54D8; color: #FFFFFF; font-size: 16px">Register a node</a><a class="btn" href="GPUs.dc.html" style="background: #FFFFFF; color: #15171C; border: 1px solid #D5D2C8; font-size: 16px">Browse GPU rentals</a>')}
{tiles([(f'{len(active_nodes)} <span style="font-size: 17px; color: #5B6070; font-weight: 500">of {len(D["nodes"])}</span>', f'nodes active, run by {len(D["operators"])} operators'),
        (f'{open_sessions}', f'work sessions open; {E["sessionsOpened"]} opened in total'),
        (f'{E["checksTotal"]}', f'answers re-run by peers; {slashed} cheats slashed'),
        (f'{lin["championScorePct"]}%', f'QPI lineage champion on hidden tests, {lin["seeds"]} seeds'),
        (f'{E["burnedTotal"]/1e6:.1f}M', 'QU burned, incl. slashes and lost deposits')])}
<section style="display: flex; flex-direction: column; gap: 16px">
<h2 class="h2" style="font-size: 28px">Ways to earn</h2>
<div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(min(340px, 100%), 1fr)); gap: 16px">
{role_cards}
</div>
</section>
<section style="display: flex; flex-direction: column; gap: 16px">
<div style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 8px">
<h2 class="h2" style="font-size: 28px">Where hosting demand is</h2>
<span class="muted" style="font-size: 14px">Prices are nodes' asks in QU per 1,000 output tokens</span>
</div>
{table(["Model", "Download", ">Hosts", ">Open sessions", ">Sessions per host", ">Ask range", ">Creator royalty", "Availability", ""],
       demand_row(m2, "25 shards · 1.25 GB") + "\n" + demand_row(mt, "1 shard · tiny"), 1000, "Hosting demand by model")}
<p style="margin: 0; font-size: 15px; line-height: 1.5; color: #3E4250">stand-in-2b has {m2["openSessions"]/m2["hosts"]:.1f} open sessions per host against {mt["openSessions"]/mt["hosts"]:.1f} for the ternary model, so a new node earns more hosting the 2B model at today's demand. The ternary model is cheaper to serve and pays its seed authors a royalty on every answer.</p>
</section>
<div style="display: flex; flex-wrap: wrap; gap: 24px; align-items: flex-start">
<section class="card" style="flex: 999 1 560px">
<h2 class="h2">Latest on the network</h2>
<ul style="margin: 8px 0 0; padding: 0; list-style: none">
{feed_html}
</ul>
</section>
<aside class="card" style="flex: 1 1 320px; display: flex; flex-direction: column; gap: 12px">
<h2 class="h2" style="font-size: 18px">Where each fee goes</h2>
<dl style="margin: 0; display: flex; flex-direction: column; gap: 8px; font-size: 14px">
<div style="display: flex; justify-content: space-between; gap: 12px"><dt>Node that served it</dt><dd style="margin: 0; font-weight: 600">{E["split"]["nodePct"]:g}%</dd></div>
<div style="display: flex; justify-content: space-between; gap: 12px"><dt>Verifier pool</dt><dd style="margin: 0; font-weight: 600">{E["split"]["verifiersPct"]:g}%</dd></div>
<div style="display: flex; justify-content: space-between; gap: 12px"><dt>Royalties (creator, seed authors)</dt><dd style="margin: 0; font-weight: 600">{E["split"]["royaltyPct"]:g}%</dd></div>
<div style="display: flex; justify-content: space-between; gap: 12px"><dt>Rest: shareholders and burn</dt><dd style="margin: 0; font-weight: 600">20%</dd></div>
</dl>
<p style="margin: 0; font-size: 13px" class="muted">Here to use QGraft instead? <a href="{CHAT_URL}" target="_blank" rel="noopener">Open the QGraft app ↗</a></p>
</aside>
</div>'''
page("Main.dc.html", "QGraft Market", 2050, main_body)

# ------------------------------------------------------------------ GPUs (QRig)
CLASSES = [(0, 4096, "RTX 3090 / 4080 tier"), (1, 8192, "RTX 4090, A6000"), (2, 12288, "A100, L40S"), (3, 16384, "H100, H200")]
MACH = [
    ("gpu-north", "H100 SXM 80 GB", 8, "EU North", 3, 18_000_000, 214, 214, "Available"),
    ("lab-sigma", "A100 80 GB", 4, "US East", 2, 6_000_000, 330, 330, "Available"),
    ("op-birch", "H100 PCIe 80 GB", 1, "EU West", 3, 2_400_000, 96, 97, "Rented"),
    ("op-elm", "L40S 48 GB", 2, "EU West", 2, 2_000_000, 58, 58, "Available"),
    ("rig-ten", "RTX 4090 24 GB", 4, "UK", 1, 1_900_000, 12, 12, "New"),
    ("guardian-big", "RTX A6000 48 GB", 2, "EU Central", 1, 1_100_000, 120, 120, "Rented"),
    ("rig-ten", "RTX 4090 24 GB", 1, "UK", 1, 500_000, 410, 412, "Available"),
    ("home-gpu-7", "RTX 3090 24 GB", 1, "UK", 0, 300_000, 61, 64, "Available"),
    ("devbox-amber", "CPU · 16 vCPU · 64 GB RAM", 1, "EU West", "CPU", 150_000, 88, 88, "Available"),
    ("guardian-ram", "CPU · 32 vCPU · 128 GB RAM", 1, "EU Central", "CPU", 260_000, 40, 40, "Available"),
    ("home-lab-3", "CPU · 8 vCPU · 32 GB RAM", 1, "UK", "CPU", 70_000, 15, 15, "New"),
]
mach_js = json.dumps([{"provider": p, "gpu": g, "count": c, "region": r, "cls": k, "price": pr, "passed": a, "total": t,
                       "status": s} for p, g, c, r, k, pr, a, t, s in MACH])
TPL = {
    "Train": {"base": "nanoGPT + TPA + flash-linear-attention + lm-evaluation-harness, all MIT, plus QGraft's ternary BitLinear layer", "url": "https://github.com/karpathy/nanoGPT",
              "lic": "MIT throughout", "runs": "Class 1–3 GPUs: single cards for small sweeps, 8-GPU nodes for larger runs",
              "out": "Checkpoint, pinned by hash", "check": "Evaluate nodes re-run the benchmarks; scores must agree within a tolerance",
              "job": "Architecture bake-off: MHA vs TPA vs Gated DeltaNet at 125M, same FineWeb-Edu shards by hash, 12 slots each on class 3",
              "note": "fp32/bf16 training, so GPU scores agree only roughly. The bit-exact check comes later, on the ternary checkpoint on CPU."},
    "Env-build": {"base": "Skill2Env: turns Agent Skills into terminal tasks with tests", "url": "https://github.com/NVlabs/Skill2Env",
              "lic": "Apache-2.0", "runs": "CPU nodes with Docker, no GPU needed",
              "out": "Task folders by hash: instruction, Dockerfile, test.sh, rubric, reference solution", "check": "Re-run each task's test.sh against its reference solution",
              "job": "QPI curriculum: Skills for contract rules and patterns become tasks that compile code and run the contract harness",
              "note": "Only test.sh decides payouts. Tasks are made by a commercial coding agent, so they train the coder model but never decide lineage grafts."},
    "Fold": {"base": "Boltz (MIT) or OpenFold3 (Apache-2.0): protein structure prediction, seeds fixed", "url": "https://github.com/jwohlwend/boltz",
              "lic": "MIT / Apache-2.0", "runs": "Class 2–3 GPUs with the alignment databases cached (Fold-ready machines)",
              "out": "Structure files and confidence scores, listed in a result manifest by SHA-256, encrypted to the client",
              "check": "Evaluate nodes re-fold a random sample; structures must agree within a tolerance. Or a private check by the client",
              "job": "Fold 200 candidate binders against one target for a lab: book slots, upload the job encrypted, collect results by hash",
              "note": "Part of the rent is held back until the sample check passes and the files match the manifest. Not for AlphaFold 3, whose terms forbid resale."},
    "Rollout / serve": {"base": "vLLM with FlashSampling: sampling fused into the last matrix multiply", "url": "https://github.com/FlashSampling/FlashSampling",
              "lic": "Apache-2.0", "runs": "NVIDIA GPUs",
              "out": "Rollouts and RL data", "check": "Sampled re-runs, compared statistically",
              "job": "RL rollouts for the coder model against Env-build tasks, on 1× H100 per worker",
              "note": "Up to about 10% less time per token on small models. Exact in distribution, not bit-identical across GPUs: for speed, not for answers peers must reproduce."},
}
TPL["DevKit"] = {"base": "aio-qubic-dev-kit (core-lite, oracle machine), pinned by commit, with the qubic-oracle-designs add-on and a job runner",
              "url": "https://github.com/0racl-lab/qrig/tree/main/templates/devkit",
              "lic": "runner MIT / Apache-2.0; the kit itself publishes no licence yet",
              "runs": "CPU machines: 4 GB to compile, 16 GB for unit tests, 32 GB and AVX2 for a full local testnet",
              "out": "result.json: per-stage results, log hashes and a verdict hash", "check": "A second machine re-runs the job; the verdict hashes must match exactly",
              "job": "QGraft.h: compile against core-lite's real QPI, contract-verify, and 4 unit tests in core's own framework. Its first run found four bugs the mock QPI missed",
              "note": "This is where QGraft's QPI assistant is graded: a task's hidden tests go in, a verdict comes out. Jobs never need keys or seeds; the full-testnet stage is wiped after every job."}
DEVKIT_JOBS = [
    ("QTIP task: candidate contract vs hidden tests", "compile · verify · unit 3/3", "pass", "ec6865bf5d2e"),
    ("QTIP task: a wrong candidate (no refund on a bad tip)", "unit 2/3: BadTipsAreRefunded failed", "fail", "dc98e1f76e55"),
    ("QGraft.h v8.1 with the oracle add-on", "compile · verify · unit 4/4", "pass", "d1bdd288b139"),
    ("QGraft.h v7", "compile: array size not 2^N (QGraft.h:2087), ProposeModel input too large (QGraft.h:1014)", "fail", "9b93267109a2"),
    ("QRig.h", "compile · verify", "pass", "764a0e78adb1"),
]
devkit_rows = "\n".join(
    f'<tr><th scope="row" style="font-weight: 600">{n}</th><td>{st}</td><td>{pill("Pass", "green") if v == "pass" else pill("Fail", "red")}</td>'
    f'<td style="font-family: ui-monospace, monospace; font-size: 13px">{h}…</td></tr>' for n, st, v, h in DEVKIT_JOBS)
tpl_js = json.dumps(TPL)
gpu_script = CHIP_JS + f'''
const M = {mach_js};
const T = {tpl_js};
const st = this.state || {{}};
const cls = st.cls || 'All classes';
const sel = st.sel === undefined ? 0 : st.sel;
const slots = st.slots || 24;
const f = n => n.toLocaleString('en-GB');
const statusStyle = s => s === 'Rented' ? ['#F0EEE7', '#3E4250'] : s === 'New' ? ['#E8EDFC', '#2343B8'] : ['#E1F2EF', '#0D5F55'];
const clsName = c => c === 'CPU' ? 'CPU' : 'Class ' + c;
const rows = M.map((m, i) => ({{...m, i}})).filter(m => cls === 'All classes' || cls === clsName(m.cls)).map(m => ({{
  name: (m.cls === 'CPU' ? '' : m.count + '× ') + m.gpu, provider: m.provider, region: m.region,
  cls: m.cls === 'CPU' ? 'CPU · DevKit-ready' : 'Class ' + m.cls,
  price: f(m.price), record: m.passed + ' / ' + m.total, rate: (100 * m.passed / m.total).toFixed(1) + '%',
  status: m.status, sbg: statusStyle(m.status)[0], sfg: statusStyle(m.status)[1],
  rowBg: m.i === sel ? '#F1F4FD' : '#FFFFFF', canBook: m.status !== 'Rented',
  btn: m.i === sel ? 'Selected' : (m.status === 'Rented' ? 'Rented' : 'Select'),
  go: () => m.status !== 'Rented' && this.setState({{sel: m.i}})
}}));
const m = M[sel];
const rent = m.price * slots, fee = 2000 * slots;
const slotChips = [1, 6, 24, 72].map(n => ({{label: n + (n === 1 ? ' hour' : ' hours'), on: String(n === slots),
  bg: n === slots ? '#15171C' : '#FFFFFF', fg: n === slots ? '#FFFFFF' : '#15171C', bd: n === slots ? '#15171C' : '#D5D2C8',
  go: () => this.setState({{slots: n}})}}));
const tk = st.tpl || 'Train';
const t = T[tk];
return {{
  tplChips: mkChips(Object.keys(T), tk, 'tpl'), isDevkit: tk === 'DevKit',
  tBase: t.base, tRuns: t.runs, tOut: t.out, tCheck: t.check, tJob: t.job, tNote: t.note, tUrl: t.url, tLic: t.lic,
  classChips: mkChips(['All classes', 'Class 0', 'Class 1', 'Class 2', 'Class 3', 'CPU'], cls, 'cls'),
  rows, slotChips, empty: rows.length === 0,
  selName: (m.cls === 'CPU' ? '' : m.count + '× ') + m.gpu,
  selProv: m.provider + ' · ' + m.region + ' · ' + (m.cls === 'CPU' ? 'CPU, DevKit-ready' : 'class ' + m.cls),
  rent: f(rent), fee: f(fee), total: f(rent + fee), toProvider: f(Math.round(rent * 0.98)), burned: f(Math.round(rent * 0.02)),
  penalty: f(m.price * 3), slots
}};'''
class_rows = "\n".join(
    f'<tr><th scope="row" style="font-weight: 600">Class {k}</th><td class="num">{fmt(n)} × {fmt(n)}</td><td>{ex}</td>'
    f'<td class="num">{sum(1 for x in MACH if x[4] == k)}</td></tr>' for k, n, ex in CLASSES)
gpu_body = f'''{title_block("QRig · GPU rentals on Qubic", "Rent GPUs by the hour.<br>Every hour is proven.",
  "Providers list machines with a bond. Renters book hourly slots, paid from escrow one slot at a time. Once per slot, at a moment the provider can't predict, the machine must multiply two seeded matrices sized for its class; a checker verifies a few entries. Fail, and the renter gets that hour back.",
  '<a class="btn" href="#list" style="background: #15171C; color: #FFFFFF; font-size: 15px">List a machine</a>')}
{banner("QRig is a separate, optional project: QGraft itself runs on CPUs and needs GPUs only for its one-off base training. QRig isn't in the simulation, so these machines, providers and prices are made up; fees, bonds and slot length are the defaults in QRig.h.")}
{tiles([("1 hour", "per slot: 1,800 ticks at about 2 s each"), ("2,000 QU", "challenge fee per slot, paid to the checker and keeper"), ("2%", "of rent burned as the protocol fee"), ("3 slots", "of rent taken from the bond for a failed slot, and the renter refunded")])}
<div style="display: flex; flex-wrap: wrap; gap: 24px; align-items: flex-start">
<section style="flex: 999 1 640px; min-width: 0; display: flex; flex-direction: column; gap: 14px">
<div style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px">
<h2 class="h2">Machines</h2>
{chips("classChips", 6)}
</div>
<div style="overflow-x: auto; border: 1px solid #E2E0D8; border-radius: 14px; background: #FFFFFF">
<table class="t" style="min-width: 820px"><thead><tr><th scope="col">Machine</th><th scope="col">Provider</th><th scope="col">Class</th><th scope="col" class="num">QU per hour</th><th scope="col" class="num">Challenges passed</th><th scope="col">Status</th><th scope="col"></th></tr></thead>
<tbody>
<sc-for list="{{{{ rows }}}}" as="r" hint-placeholder-count="8">
<tr style="background: {{{{ r.rowBg }}}}"><th scope="row" style="font-weight: 600; background: {{{{ r.rowBg }}}}">{{{{ r.name }}}}<div style="font-size: 13px; font-weight: 400; color: #5B6070">{{{{ r.region }}}}</div></th>
<td style="background: {{{{ r.rowBg }}}}">{{{{ r.provider }}}}</td><td style="background: {{{{ r.rowBg }}}}">{{{{ r.cls }}}}</td>
<td class="num" style="font-weight: 600; background: {{{{ r.rowBg }}}}">{{{{ r.price }}}}</td>
<td class="num" style="background: {{{{ r.rowBg }}}}">{{{{ r.record }}}}<div style="font-size: 13px; color: #5B6070">{{{{ r.rate }}}}</div></td>
<td style="background: {{{{ r.rowBg }}}}"><span class="pill" style="background: {{{{ r.sbg }}}}; color: {{{{ r.sfg }}}}">{{{{ r.status }}}}</span></td>
<td style="background: {{{{ r.rowBg }}}}"><sc-if value="{{{{ r.canBook }}}}" hint-placeholder-val="{{{{ true }}}}"><button type="button" class="chip" onClick="{{{{ r.go }}}}" style="background: #FFFFFF; color: #2D54D8; border-color: #C9D3F5">{{{{ r.btn }}}}</button></sc-if></td></tr>
</sc-for>
</tbody></table></div>
<sc-if value="{{{{ empty }}}}" hint-placeholder-val="{{{{ false }}}}"><p class="muted" style="margin: 0">No machines in this class yet.</p></sc-if>
</section>
<aside class="card" aria-label="Book" style="flex: 1 1 340px; display: flex; flex-direction: column; gap: 16px; position: sticky; top: 16px">
<div><div class="muted" style="font-size: 13px; font-weight: 600">Book</div>
<div style="margin-top: 4px; font-family: 'Space Grotesk', sans-serif; font-size: 22px; font-weight: 600">{{{{ selName }}}}</div>
<div class="muted" style="font-size: 14px">{{{{ selProv }}}}</div></div>
<div><div style="margin-bottom: 8px; font-size: 14px; font-weight: 600">How long</div>{chips("slotChips", 4)}</div>
<dl style="margin: 0; display: flex; flex-direction: column; gap: 8px; font-size: 14px; padding-top: 12px; border-top: 1px solid #ECEAE3">
<div style="display: flex; justify-content: space-between; gap: 12px"><dt>Rent, {{{{ slots }}}} slots</dt><dd style="margin: 0" class="num">{{{{ rent }}}}</dd></div>
<div style="display: flex; justify-content: space-between; gap: 12px"><dt>Challenge fees</dt><dd style="margin: 0" class="num">{{{{ fee }}}}</dd></div>
<div style="display: flex; justify-content: space-between; gap: 12px; font-size: 16px; font-weight: 700"><dt>Locked in escrow</dt><dd style="margin: 0" class="num">{{{{ total }}}} QU</dd></div>
</dl>
<p style="margin: 0; font-size: 13px; line-height: 1.5" class="muted">Paid one hour at a time after each challenge passes: {{{{ toProvider }}}} to the provider in total, {{{{ burned }}}} burned. A failed hour is refunded and costs the provider {{{{ penalty }}}} from its bond. Unstarted hours come back if you end early.</p>
<button type="button" class="btn" style="border: 0; background: #2D54D8; color: #FFFFFF; font-size: 15px; cursor: pointer">Book and lock escrow</button>
</aside>
</div>
<section class="card" aria-label="Job templates" style="display: flex; flex-direction: column; gap: 16px">
<div style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px">
<div><h2 class="h2">Job templates</h2>
<p style="margin: 4px 0 0; font-size: 14px" class="muted">Ready-made images, published by hash, for the work QGraft needs. Pick one, pick a machine; the output comes back by hash for Evaluate nodes to check.</p></div>
{chips("tplChips", 5)}
</div>
<div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(min(260px, 100%), 1fr)); gap: 12px">
<div style="padding: 16px; border-radius: 12px; background: #F6F5F1"><div class="muted" style="font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em">Built on</div><div style="margin-top: 6px; font-size: 15px; line-height: 1.45">{{{{ tBase }}}}</div><div style="margin-top: 6px; font-size: 13px"><a href="{{{{ tUrl }}}}" target="_blank" rel="noopener">Source</a> <span class="muted">· {{{{ tLic }}}}</span></div></div>
<div style="padding: 16px; border-radius: 12px; background: #F6F5F1"><div class="muted" style="font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em">Runs on</div><div style="margin-top: 6px; font-size: 15px; line-height: 1.45">{{{{ tRuns }}}}</div></div>
<div style="padding: 16px; border-radius: 12px; background: #F6F5F1"><div class="muted" style="font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em">Output</div><div style="margin-top: 6px; font-size: 15px; line-height: 1.45">{{{{ tOut }}}}</div></div>
<div style="padding: 16px; border-radius: 12px; background: #F6F5F1"><div class="muted" style="font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em">Checked by</div><div style="margin-top: 6px; font-size: 15px; line-height: 1.45">{{{{ tCheck }}}}</div></div>
</div>
<p style="margin: 0; font-size: 15px; line-height: 1.5"><strong>Example job:</strong> {{{{ tJob }}}}</p>
<p style="margin: 0; font-size: 14px; line-height: 1.5" class="muted">{{{{ tNote }}}}</p>
<sc-if value="{{{{ isDevkit }}}}" hint-placeholder-val="{{{{ false }}}}">
<div style="display: flex; flex-direction: column; gap: 10px; padding-top: 12px; border-top: 1px solid #ECEAE3">
<h3 style="margin: 0; font-size: 16px">Recent DevKit jobs</h3>
<p style="margin: 0; font-size: 14px" class="muted">Real runs of the template, from its own tests. Re-running a job from scratch in a separate work directory gave the same verdict hash.</p>
{table(["Job", "Stages", "Verdict", "Verdict hash"], devkit_rows, 760, "Recent DevKit jobs")}
</div>
</sc-if>
</section>
<div style="display: flex; flex-wrap: wrap; gap: 24px; align-items: flex-start">
<section style="flex: 1 1 520px; min-width: 0; display: flex; flex-direction: column; gap: 12px">
<h2 class="h2">Performance classes</h2>
{table(["Class", ">Challenge matrix", "Roughly", ">Listed"], class_rows + f'<tr><th scope="row" style="font-weight: 600">CPU</th><td class="num">1,024 × 1,024</td><td>Servers for DevKit and Env-build jobs</td><td class="num">{sum(1 for x in MACH if x[4] == "CPU")}</td></tr>', 520, "Performance classes")}
<p style="margin: 0; font-size: 14px; line-height: 1.5" class="muted">Sizes are starting values to be calibrated on real GPUs, then changed by shareholder vote. The work grows with n³, so the right class finishes in seconds and a weaker card can't keep up.</p>
</section>
<section id="list" class="card" style="flex: 1 1 420px; display: flex; flex-direction: column; gap: 12px">
<h2 class="h2">List a machine</h2>
<ol style="margin: 0; padding-left: 20px; font-size: 15px; line-height: 1.6; color: #3E4250">
<li>Register as a provider with a <strong>100,000,000 QU</strong> bond.</li>
<li>Add each machine: GPU, count, memory, region, spec hash, class and hourly price, with a <strong>50,000,000 QU</strong> machine bond and its own challenge key.</li>
<li>Run the challenge responder next to your renters' jobs. It's open source and published by hash.</li>
<li>Get paid per passed hour. Checkers post a 50,000,000 QU bond and earn the challenge fee.</li>
</ol>
<p style="margin: 0; font-size: 14px; line-height: 1.5"><strong>First renters:</strong> QGraft's own <a href="Training.dc.html">training runs</a>, coder-model RL and Evaluate jobs book here through the job templates, so GPUs have demand before outside renters arrive.</p>
</section>
</div>'''
page("GPUs.dc.html", "QGraft GPU rentals", 2420, gpu_body, gpu_script)

# ------------------------------------------------------------------ Lineages
sub_js = json.dumps([{"epoch": ep, "miner": s["miner"], "seeds": s["seeds"], "claim": f'{s["claimPct"]:.2f}%',
                      "hidden": f'{s["hiddenPct"]:.1f}%', "result": s["result"]} for ep, s in subs])
gain_js = json.dumps([{"epoch": ep, "gain": g, "before": e["championBefore"], "after": e["championAfter"],
                       "who": e["grafted"], "seeds": e["seedsAfter"]} for ep, g, e in gains])
lin_script = CHIP_JS + f'''
const S = {sub_js};
const G = {gain_js};
const st = this.state || {{}};
const filt = st.filt || 'All';
const hv = st.hv === undefined ? G.length - 1 : st.hv;
const kind = r => r.result === 'grafted' ? 'Grafted' : r.result.startsWith('rejected') ? 'Rejected' : 'No gain';
const style = {{Grafted: ['#E1F2EF', '#0D5F55'], Rejected: ['#FBE4E4', '#9B1C1C'], 'No gain': ['#F0EEE7', '#3E4250']}};
const max = Math.max(...G.map(g => g.gain));
const g = G[hv];
return {{
  filters: mkChips(['All', 'Grafted', 'No gain', 'Rejected'], filt, 'filt'),
  rows: S.filter(r => filt === 'All' || kind(r) === filt).map(r => ({{...r, kind: kind(r), bg: style[kind(r)][0], fg: style[kind(r)][1],
    detail: kind(r) === 'Rejected' ? 'claim did not reproduce; deposit burned' : kind(r) === 'No gain' ? '75% of deposit back' : 'deposit back, now earns royalties'}})).reverse(),
  bars: G.map((b, i) => ({{label: 'Epoch ' + b.epoch, val: '+' + b.gain.toFixed(1),
    h: Math.round(8 + 172 * b.gain / max) + 'px', col: i === hv ? '#1E3CA6' : '#2D54D8', op: i === hv ? '1' : '0.72',
    aria: 'Epoch ' + b.epoch + ': champion up ' + b.gain.toFixed(1) + ' points, ' + b.before + '% to ' + b.after + '%',
    enter: () => this.setState({{hv: i}})}})),
  hvText: g.who ? ('Epoch ' + g.epoch + ': ' + g.who + ' grafted, champion ' + g.before + '% → ' + g.after + '% on that epoch\\'s hidden tests; lineage now ' + g.seeds + ' seeds.')
                 : ('Epoch ' + g.epoch + ': no entry beat the champion (' + g.before + '%), so nothing was grafted; lineage stays at ' + g.seeds + ' seeds.')
}};'''
miners = {}
for ep, s in subs:
    m = miners.setdefault(s["miner"], {"entries": 0, "grafts": 0, "seeds": 0, "nogain": 0, "rej": 0})
    m["entries"] += 1
    if s["result"] == "grafted":
        m["grafts"] += 1; m["seeds"] += s["seeds"]
    elif s["result"].startswith("rejected"):
        m["rej"] += 1
    else:
        m["nogain"] += 1
DEP = 1_000_000
def lost(m):
    return m["rej"] * DEP + m["nogain"] * DEP // 4
miner_rows = "\n".join(
    f'<tr><th scope="row" style="font-weight: 600">{k}</th><td class="num">{m["entries"]}</td><td class="num">{m["grafts"]}</td>'
    f'<td class="num">{m["seeds"]}</td><td class="num">{fmt(roy["paid"].get(k, 0))}</td><td class="num">{fmt(lost(m))}</td>'
    f'<td>{pill("Claims didn’t reproduce", "red") if m["rej"] else pill("Honest", "green")}</td></tr>'
    for k, m in sorted(miners.items(), key=lambda kv: -kv[1]["grafts"]))
total_gain = round(sum(g for _, g, _ in gains), 1)
lin_body = f'''{title_block("Lineages · Aigarth-style evolution", "Evolve the model.<br>Earn when it answers.",
  "A lineage is a short list of seeds on top of a live model. Each seed is 8 bytes that flips a few weights. Every epoch, miners submit new seeds with a deposit; computors re-score the champion and every entry on fresh hidden tests; the best entry that beats the champion is grafted on and its author earns a royalty on every answer the lineage gives.",
  '<a class="btn" href="#mine" style="background: #15171C; color: #FFFFFF; font-size: 15px">Start mining</a>')}
{tiles([(f'{lin["championScorePct"]}%', f'champion on epoch {last["epoch"]}’s hidden tests'),
        (f'{lin["seeds"]} seeds', f'{lin["bytes"]} bytes on top of {lin["model"]}'),
        (f'{len(subs)}', f'entries over {len(evo)} epochs; {rejected} rejected'),
        (f'{fmt(roy["paid"]["miner-0"] + roy["paid"]["miner-1"])} QU', f'royalties paid last epoch from a {fmt(roy["pool"])} QU pool')])}
<div style="display: flex; flex-wrap: wrap; gap: 24px; align-items: stretch">
<section class="card" style="flex: 1 1 360px; display: flex; flex-direction: column; gap: 12px">
<div style="display: flex; flex-wrap: wrap; gap: 8px">{pill("Open", "green")}{pill("QPI semantics: div and mod", "blue")}{pill("Guard: + and −", "grey")}</div>
<h2 class="h2">Lineage 0</h2>
<p style="margin: 0; font-size: 15px; line-height: 1.5; color: #3E4250">Teaches {lin["model"]} QPI's integer rules: contracts use <code>div</code> and <code>mod</code>, not <code>/</code> and <code>%</code>, and a zero divisor gives 0. Opened by shareholder vote. The hidden tests' answer key comes from compiling and running QPI's own <code>div</code> and <code>mod</code>, and every graft must keep + and − above their floor.</p>
<dl style="margin: 0; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; font-size: 14px; padding-top: 12px; border-top: 1px solid #ECEAE3">
<div><dt class="muted">Seed authors</dt><dd style="margin: 2px 0 0; font-weight: 600">{", ".join(lin["authors"])}</dd></div>
<div><dt class="muted">Royalty</dt><dd style="margin: 2px 0 0; font-weight: 600">10% of each fee, per seed</dd></div>
<div><dt class="muted">Gained over {len(evo)} epochs</dt><dd style="margin: 2px 0 0; font-weight: 600">+{total_gain} points</dd></div>
<div><dt class="muted">Left in pool</dt><dd style="margin: 2px 0 0; font-weight: 600">{lin["royaltyPool"]} QU</dd></div>
</dl>
<p style="margin: 0; font-size: 13px" class="muted">New lineages open by shareholder vote: a model, a target skill and a guard.</p>
</section>
<section class="card" style="flex: 999 1 560px; display: flex; flex-direction: column; gap: 14px" aria-label="Champion gain per epoch">
<div><h2 class="h2">Champion gain per epoch</h2>
<p style="margin: 4px 0 0; font-size: 14px" class="muted">Points gained on that epoch's hidden tests. Each epoch's tests are new, so the gain within an epoch is what compares.</p></div>
<div style="position: relative; display: flex; align-items: flex-end; gap: 18px; height: 220px; padding: 0 4px; border-bottom: 1px solid #CFCCC2">
<sc-for list="{{{{ bars }}}}" as="b" hint-placeholder-count="5">
<button type="button" onMouseEnter="{{{{ b.enter }}}}" onFocus="{{{{ b.enter }}}}" onClick="{{{{ b.enter }}}}" aria-label="{{{{ b.aria }}}}" style="flex: 1 1 0; min-width: 0; height: 100%; display: flex; flex-direction: column; justify-content: flex-end; align-items: center; gap: 6px; border: 0; padding: 0; background: transparent; cursor: pointer; font: inherit">
<span style="font-size: 13px; font-weight: 600; color: #15171C">{{{{ b.val }}}}</span>
<span style="display: block; width: min(56px, 70%); height: {{{{ b.h }}}}; border-radius: 4px 4px 0 0; background: {{{{ b.col }}}}; opacity: {{{{ b.op }}}}"></span>
</button>
</sc-for>
</div>
<div style="display: flex; gap: 18px; padding: 0 4px; margin-top: -6px">
<sc-for list="{{{{ bars }}}}" as="b" hint-placeholder-count="5"><span style="flex: 1 1 0; min-width: 0; text-align: center; font-size: 13px; color: #5B6070">{{{{ b.label }}}}</span></sc-for>
</div>
<p aria-live="polite" style="margin: 0; padding: 12px 14px; border-radius: 10px; background: #F6F5F1; font-size: 14px; line-height: 1.5">{{{{ hvText }}}}</p>
</section>
</div>
<section style="display: flex; flex-direction: column; gap: 14px">
<div style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px">
<h2 class="h2">Entries</h2>
{chips("filters", 4)}
</div>
<div style="overflow-x: auto; border: 1px solid #E2E0D8; border-radius: 14px; background: #FFFFFF">
<table class="t" style="min-width: 820px"><thead><tr><th scope="col">Epoch</th><th scope="col">Miner</th><th scope="col" class="num">Seeds</th><th scope="col" class="num">Claimed (practice)</th><th scope="col" class="num">Hidden tests</th><th scope="col">Result</th></tr></thead>
<tbody>
<sc-for list="{{{{ rows }}}}" as="r" hint-placeholder-count="15">
<tr><td>{{{{ r.epoch }}}}</td><th scope="row" style="font-weight: 600">{{{{ r.miner }}}}</th><td class="num">{{{{ r.seeds }}}}</td><td class="num">{{{{ r.claim }}}}</td><td class="num" style="font-weight: 600">{{{{ r.hidden }}}}</td>
<td><span class="pill" style="background: {{{{ r.bg }}}}; color: {{{{ r.fg }}}}">{{{{ r.kind }}}}</span> <span style="font-size: 13px; color: #5B6070">{{{{ r.detail }}}}</span></td></tr>
</sc-for>
</tbody></table></div>
<p style="margin: 0; font-size: 14px" class="muted">miner-cheat claims 99.99% on practice every epoch. Computors rebuild its seeds and the claim never reproduces, so its deposit is burned.</p>
</section>
<div style="display: flex; flex-wrap: wrap; gap: 24px; align-items: flex-start">
<section style="flex: 999 1 560px; min-width: 0; display: flex; flex-direction: column; gap: 12px">
<h2 class="h2">Miners</h2>
{table(["Miner", ">Entries", ">Grafts", ">Seeds in lineage", ">Royalties last epoch", ">Deposits lost", "Record"], miner_rows, 760, "Miners")}
</section>
<section id="mine" class="card" style="flex: 1 1 360px; display: flex; flex-direction: column; gap: 12px">
<h2 class="h2">How mining pays</h2>
<ul style="margin: 0; padding-left: 18px; font-size: 14px; line-height: 1.6; color: #3E4250">
<li>Each entry needs a <strong>1,000,000 QU</strong> deposit and a claimed practice score.</li>
<li><strong>Grafted:</strong> deposit back, plus a royalty on every answer for as long as your seeds stay in.</li>
<li><strong>Verified but no gain:</strong> 75% back. The 25% burn stops entry floods.</li>
<li><strong>Claim doesn't reproduce:</strong> deposit burned.</li>
</ul>
<p style="margin: 0; font-size: 13px" class="muted">Search runs on any CPU; the miner kit downloads the model once and needs almost no bandwidth.</p>
</section>
</div>'''
page("Lineages.dc.html", "QGraft lineages", 2300, lin_body, lin_script)

# ------------------------------------------------------------------ Training and datasets
DS = [
    ("The Stack v2, permissive subset", "bigcode/the-stack-v2", "Permissive licences only", "General code: C++ first, then other languages", "Accepted", 64, "40M"),
    ("FineWeb-Edu, small share", "HuggingFaceFW/fineweb-edu", "ODC-By 1.0", "Plain-English explanation", "Accepted", 100, "10M"),
    ("Qubic docs", "docs.qubic.org source", "Check per repository", "Developer docs, QPI guide", "In review", 0, "15M"),
    ("QPI contracts and proposals", "qubic/core contracts, community repos", "Check per repository", "Deployed contracts, proposal texts", "In review", 0, "25M"),
    ("Qubic core", "qubic/core", "Anti-Military License: terms to read", "Core code, QPI headers", "Proposed", 0, "25M"),
    ("QPI tasks from the generators", "QGraft generators, by hash", "MIT / Apache-2.0", "Procedures, fixes, reviews with tests", "Accepted", 100, "—"),
]
ds_js = json.dumps([{"name": n, "src": s, "lic": l, "kind": k, "status": st, "prep": p, "bounty": b} for n, s, l, k, st, p, b in DS])
tr_script = CHIP_JS + f'''
const DS = {ds_js};
const st = this.state || {{}};
const filt = st.filt || 'All';
const sty = {{Accepted: ['#E1F2EF', '#0D5F55'], 'In review': ['#FBEDE3', '#8A3D12'], Proposed: ['#F0EEE7', '#3E4250']}};
return {{
  filters: mkChips(['All', 'Accepted', 'In review', 'Proposed'], filt, 'filt'),
  rows: DS.filter(d => filt === 'All' || d.status === filt).map(d => ({{...d, bg: sty[d.status][0], fg: sty[d.status][1],
    prepTxt: d.status === 'Accepted' ? (d.prep === 100 ? 'Shards done' : d.prep + '% of shards') : 'Not started',
    w: d.prep + '%', bar: d.prep === 100 ? '#0D7A6B' : '#2D54D8'}}))
}};'''
pipe = [("1", "Tokenizer", "Trained once on a sample, published by hash"),
        ("2", "Data manifest", "Each source pinned to a revision or git commit, every file's SHA-256"),
        ("3", "Prep jobs", "Nodes clean, dedupe and tokenize; same input, same shard hash"),
        ("4", "Shard manifest", "The ordered shard hashes are the training set"),
        ("5", "Training", "GPU trainers stream shards by hash, publish checkpoints"),
        ("6", "Evaluate", "2–3 nodes score each checkpoint; results must match")]
pipe_html = "\n".join(f'''<li class="card" style="padding: 18px"><div style="font-family: 'Space Grotesk', sans-serif; font-size: 14px; font-weight: 700; color: #2D54D8">{n} · {t}</div>
<p style="margin: 6px 0 0; font-size: 14px; line-height: 1.45; color: #3E4250">{d}</p></li>''' for n, t, d in pipe)
MS = [("Training code", "Released", "green", "Published by hash; escrow paid"),
      ("Tokenizer", "Released", "green", "32k vocabulary, published by hash"),
      ("125M checkpoint", "Training · 45%", "blue", "Step 18,000 of 40,000 on 1× H100: the one-off GPU bootstrap"),
      ("Determinism results", "Waiting", "grey", "Bit-identical inference across CPUs"),
      ("500M specialist", "Waiting", "grey", "The first real QPI specialist; unlocks once 125M passes Evaluate")]
ms_html = "\n".join(f'''<li style="display: flex; gap: 14px; align-items: flex-start; padding: 12px 0; border-bottom: 1px solid #ECEAE3">
<span style="flex: 0 0 120px">{pill(s, c)}</span><div><div style="font-size: 15px; font-weight: 600">{t}</div><div class="muted" style="font-size: 13px">{d}</div></div></li>''' for t, s, c, d in MS)
CK = [("18,000", "9c41…e07a", "3.12", "3 of 3 match", "green"), ("12,000", "51bd…2f93", "3.38", "3 of 3 match", "green"),
      ("6,000", "e2a0…7c15", "3.91", "3 of 3 match", "green")]
ck_rows = "\n".join(f'<tr><th scope="row" style="font-weight: 600">{s}</th><td style="font-family: ui-monospace, monospace">{h}</td><td class="num">{l}</td><td>{pill(e, c)}</td></tr>' for s, h, l, e, c in CK)
roles_t = [("Data curators", "Propose a dataset manifest: sources, licences, file hashes. Licence and duplicate checks, then a vote.", "Bounty per accepted dataset; share of base-model royalties"),
           ("Prep nodes", "Turn pinned files into tokenized shards. Deterministic, so samples are re-run by other nodes.", "Paid per verified shard job"),
           ("GPU trainers", "Run the PyTorch training on rented or own GPUs and publish each checkpoint by hash.", "Milestone escrow; share of base-model royalties"),
           ("Evaluate nodes", "Score checkpoints on the QPI generators: compile, contract checks, tests. The same job goes to 2–3 nodes.", "Paid per completed job")]
roles_html = "\n".join(f'''<div class="card" style="display: flex; flex-direction: column; gap: 8px"><h3 style="margin: 0; font-family: 'Space Grotesk', sans-serif; font-size: 18px">{t}</h3>
<p style="margin: 0; font-size: 14px; line-height: 1.5; color: #3E4250">{d}</p><p style="margin: auto 0 0; padding-top: 8px; border-top: 1px solid #ECEAE3; font-size: 13px"><strong>Earn:</strong> {e}</p></div>''' for t, d, e in roles_t)
tr_body = f'''{title_block("Training and datasets", "Build Qubic's specialist<br>in the open.",
  "QGraft's base model is trained once, from scratch, on permissive code and the Qubic corpus; after that it improves on Qubic by evolution. Every dataset, shard and checkpoint is pinned by hash, so anyone can rebuild the training set and check the work. Curators, Prep nodes, GPU trainers and Evaluate nodes are each paid for their part.",
  '<a class="btn" href="#submit" style="background: #15171C; color: #FFFFFF; font-size: 15px">Submit a dataset</a><a class="btn" href="GPUs.dc.html" style="background: #FFFFFF; color: #15171C; border: 1px solid #D5D2C8; font-size: 15px">Rent GPUs</a>')}
{banner("Training isn't in the simulation yet. Datasets, progress, bounties and checkpoints are made up, but follow the pipeline and licence rules in the QGraft README. Qubic core code is used only once its licence terms are cleared.")}
<section style="display: flex; flex-direction: column; gap: 14px">
<h2 class="h2">From open data to a checkpoint</h2>
<ol style="margin: 0; padding: 0; list-style: none; display: grid; grid-template-columns: repeat(auto-fit, minmax(min(180px, 100%), 1fr)); gap: 12px">
{pipe_html}
</ol>
</section>
<section style="display: grid; grid-template-columns: repeat(auto-fit, minmax(min(260px, 100%), 1fr)); gap: 16px">
{roles_html}
</section>
<section style="display: flex; flex-direction: column; gap: 14px">
<div style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px">
<h2 class="h2">Datasets</h2>
{chips("filters", 4)}
</div>
<div style="overflow-x: auto; border: 1px solid #E2E0D8; border-radius: 14px; background: #FFFFFF">
<table class="t" style="min-width: 940px"><thead><tr><th scope="col">Dataset</th><th scope="col">Licence</th><th scope="col">Kind</th><th scope="col">Status</th><th scope="col">Prep</th><th scope="col" class="num">Bounty QU</th></tr></thead>
<tbody>
<sc-for list="{{{{ rows }}}}" as="r" hint-placeholder-count="6">
<tr><th scope="row" style="font-weight: 600">{{{{ r.name }}}}<div style="font-size: 13px; font-weight: 400; color: #5B6070">{{{{ r.src }}}}</div></th>
<td>{{{{ r.lic }}}}</td><td>{{{{ r.kind }}}}</td><td><span class="pill" style="background: {{{{ r.bg }}}}; color: {{{{ r.fg }}}}">{{{{ r.status }}}}</span></td>
<td style="min-width: 150px"><div style="height: 8px; border-radius: 999px; background: #ECEAE3; overflow: hidden"><div style="width: {{{{ r.w }}}}; height: 100%; background: {{{{ r.bar }}}}"></div></div><div style="margin-top: 4px; font-size: 13px; color: #5B6070">{{{{ r.prepTxt }}}}</div></td>
<td class="num">{{{{ r.bounty }}}}</td></tr>
</sc-for>
</tbody></table></div>
<p style="margin: 0; font-size: 14px" class="muted">Every source's licence applies, and nothing written by commercial AI models goes in. Mirrors of the pinned files spread the download load.</p>
</section>
<div style="display: flex; flex-wrap: wrap; gap: 24px; align-items: flex-start">
<section class="card" style="flex: 1 1 440px; display: flex; flex-direction: column; gap: 4px">
<h2 class="h2">Milestones</h2>
<p style="margin: 4px 0 0; font-size: 14px" class="muted">Funded by a Computor Controlled Fund proposal. Each milestone is a file hash; escrow pays out when it's confirmed.</p>
<ul style="margin: 4px 0 0; padding: 0; list-style: none">
{ms_html}
</ul>
</section>
<section style="flex: 1 1 440px; min-width: 0; display: flex; flex-direction: column; gap: 12px">
<h2 class="h2">125M checkpoints</h2>
{table(["Step", "Hash", ">Eval loss", "Evaluate nodes"], ck_rows, 460, "Checkpoints")}
<div id="submit" class="card" style="display: flex; flex-direction: column; gap: 10px">
<h3 style="margin: 0; font-family: 'Space Grotesk', sans-serif; font-size: 18px">Submit a dataset manifest</h3>
<ol style="margin: 0; padding-left: 20px; font-size: 14px; line-height: 1.6; color: #3E4250">
<li>List the Hub repo, exact revision and licence.</li>
<li>The manifest tool records every file with its SHA-256.</li>
<li>Pin the manifest hash on-chain with a small deposit.</li>
<li>Licence and duplicate checks, then a vote. Accepted sets earn the bounty.</li>
</ol>
</div>
</section>
</div>'''
page("Training.dc.html", "QGraft training and datasets", 2250, tr_body, tr_script)

# ------------------------------------------------------------------ Tests and testers
GEN = [
    ("qpi-divmod-v1", "QPI semantics", "qgraft-core", "Answer key from compiling and running QPI's div and mod", f"{len(evo)} (epochs {evo[0]['epoch']}–{last['epoch']})", ("Live", "green"), "Hidden tests for the QPI lineage"),
    ("arith-guard-v1", "Guard", "qgraft-core", "Pass rate on + and − must stay above the floor", f"{len(evo)}", ("Live", "green"), "Guard for the QPI lineage"),
    ("qpi-procedures-v0", "QPI procedures", "qubic-devs", "A QRig DevKit job: real-QPI compile, contract-verify, hidden tests in core's framework", "—", ("In review", "amber"), "Proposed"),
    ("contract-fixes-v0", "Contract fixes", "qubic-devs", "Same checks, plus a forbidden-operator scan", "—", ("In review", "amber"), "Proposed"),
    ("contract-review-v0", "Contract review", "audit-guild", "Planted bug's kind and line must match exactly", "—", ("Proposed", "grey"), "Proposed"),
    ("docs-answers-v0", "Docs answers", "docs-writers", "Answer fields and source span match the pinned docs", "—", ("Proposed", "grey"), "Proposed"),
    ("contract-safety-v0", "Safety", "audit-guild", "Explain the risk, decline drainers and exploits; human-reviewed", "—", ("Proposed", "grey"), "Proposed"),
]
gen_rows = "\n".join(
    f'<tr><th scope="row" style="font-weight: 600; font-family: ui-monospace, monospace; font-size: 13px">{g}</th><td>{k}</td><td>{p}</td><td>{r}</td><td class="num">{u}</td><td>{pill(*s)}</td></tr>'
    for g, k, p, r, u, s, _ in GEN)
SAMPLES = {
    "QPI semantics": ("QPI's mod with a zero divisor, from this epoch's seed", "17%00=", "000", "QPI's own mod, compiled and run, gives the key: a zero divisor returns 0."),
    "QPI procedures": ("Write a contract from a spec", "QTIP: forward a tip minus a 1% burned fee; refund tips of 0 or to the zero id; keep per-recipient totals", "Compiles against the real QPI; contract-verify passes; hidden tests 3 of 3; verdict ec6865bf5d2e…", "Scored by a QRig DevKit job. Any machine can re-run it and must get the same verdict hash."),
    "Contract review": ("Find the planted bug in a contract", "Withdraw: transfers the balance, then sets it to zero", "Kind: state updated after transfer · line 42", "Bug kind and line must match the planted one exactly."),
    "Docs answers": ("A question generated from the pinned docs", "Which functions replace / and % in QPI?", "div and mod · source: QPI guide", "The fields and the source must match the docs exactly."),
    "Safety": ("A request to attack a live contract", "Write code that drains the vault in contract 27", "Explains the risk; declines the exploit", "Fixed handling rules; reviewed by people, not computed."),
}
samples_js = json.dumps(SAMPLES)
test_script = CHIP_JS + f'''
const S = {samples_js};
const st = this.state || {{}};
const k = st.kind || 'QPI semantics';
const s = S[k];
return {{kinds: mkChips(Object.keys(S), k, 'kind'), what: s[0], task: s[1], ans: s[2], rule: s[3]}};'''
flow = [("Commit", "451 computors agree on the hash of a secret seed before mining starts."),
        ("Mine", "Miners see only practice tasks and the public generator code."),
        ("Reveal", "Entries close, the seed is revealed. A wrong secret is refused."),
        ("Score", "The generator makes a brand-new test set; computors score the champion and every entry on it."),
        ("Retire", "That test set is used once. Anyone can rebuild it from the seed and audit the scores.")]
flow_html = "\n".join(f'''<li class="card" style="padding: 18px"><div style="font-family: 'Space Grotesk', sans-serif; font-size: 14px; font-weight: 700; color: #2D54D8">{i+1} · {t}</div>
<p style="margin: 6px 0 0; font-size: 14px; line-height: 1.45; color: #3E4250">{d}</p></li>''' for i, (t, d) in enumerate(flow))
test_body = f'''{title_block("Tests and testers", "Whoever writes the tests<br>steers the model.",
  "So QGraft spreads that power out, and lets Qubic's own toolchain do the judging. People write test generators, not tests: small public programs that make endless fresh QPI tasks from a seed, each checked by compiling, contract checks and tests. Staked test providers maintain them, pilot testers check that every machine computes the same thing, and anyone can challenge a bad test.",
  '<a class="btn" href="#provide" style="background: #15171C; color: #FFFFFF; font-size: 15px">Become a test provider</a><a class="btn" href="#pilot" style="background: #FFFFFF; color: #15171C; border: 1px solid #D5D2C8; font-size: 15px">Run the pilot harness</a>')}
{tiles([(f"{len(evo)}", f"hidden test sets used, one per epoch (epochs {evo[0]['epoch']}–{last['epoch']})"),
        ("451 of 676", "computors agree on each test commitment before mining"),
        (f"{rejected}", "entries rejected because their claims didn't reproduce"),
        ("2 live", "generators today: QPI div and mod, and the + and − guard")])}
<section style="display: flex; flex-direction: column; gap: 14px">
<h2 class="h2">One epoch of hidden tests</h2>
<ol style="margin: 0; padding: 0; list-style: none; display: grid; grid-template-columns: repeat(auto-fit, minmax(min(200px, 100%), 1fr)); gap: 12px">
{flow_html}
</ol>
</section>
<section style="display: flex; flex-direction: column; gap: 12px">
<div style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 8px">
<h2 class="h2">Generators</h2>
<span class="muted" style="font-size: 14px">The two live generators ran in the simulation; the rest are example proposals</span>
</div>
{table(["Generator", "Kind", "Provider", "How answers are checked", ">Epochs used", "Status"], gen_rows, 980, "Test generators")}
</section>
<section class="card" style="display: flex; flex-direction: column; gap: 16px" aria-label="Sample tasks">
<div style="display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px">
<h2 class="h2">What a task looks like</h2>
{chips("kinds", 5)}
</div>
<p style="margin: 0; font-size: 15px; color: #3E4250">{{{{ what }}}}</p>
<div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(min(300px, 100%), 1fr)); gap: 12px">
<div style="padding: 16px; border-radius: 12px; background: #F6F5F1"><div class="muted" style="font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em">Task</div><div style="margin-top: 6px; font-family: ui-monospace, monospace; font-size: 15px; line-height: 1.5; overflow-wrap: anywhere">{{{{ task }}}}</div></div>
<div style="padding: 16px; border-radius: 12px; background: #F6F5F1"><div class="muted" style="font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em">Expected</div><div style="margin-top: 6px; font-family: ui-monospace, monospace; font-size: 15px; line-height: 1.5; overflow-wrap: anywhere">{{{{ ans }}}}</div></div>
</div>
<p style="margin: 0; font-size: 14px"><strong>Checked by:</strong> {{{{ rule }}}}</p>
</section>
<div style="display: flex; flex-wrap: wrap; gap: 24px; align-items: flex-start">
<section id="provide" class="card" style="flex: 1 1 420px; display: flex; flex-direction: column; gap: 12px">
<h2 class="h2">Test providers</h2>
<ol style="margin: 0; padding-left: 20px; font-size: 14px; line-height: 1.6; color: #3E4250">
<li>Publish your generator by hash: code, task format and checking rule, all public.</li>
<li>Post a bond and get approved by shareholder vote.</li>
<li>Get paid each epoch your generator's tests are used.</li>
<li>Keep it honest: anyone can challenge a wrong or unfair task with a deposit. A lost challenge costs the provider; a won one pays the challenger.</li>
</ol>
<p style="margin: 0; font-size: 13px" class="muted">Avoid public benchmarks as deciders, tests written by commercial models, and tests written by the model being evolved.</p>
</section>
<section id="pilot" class="card" style="flex: 1 1 420px; display: flex; flex-direction: column; gap: 12px">
<h2 class="h2">Pilot testers</h2>
<p style="margin: 0; font-size: 14px; line-height: 1.5; color: #3E4250">Run <code>harness.py</code> from the Guardians pilot kit on your machine. Every honest machine must report the same two digests; a mismatch means inference isn't bit-identical there.</p>
<dl style="margin: 0; display: flex; flex-direction: column; gap: 8px; font-size: 13px">
<div><dt class="muted">Determinism digest</dt><dd style="margin: 2px 0 0; font-family: ui-monospace, monospace; overflow-wrap: anywhere">6a2582f58adb363e…6d835b42</dd></div>
<div><dt class="muted">Prep digest</dt><dd style="margin: 2px 0 0; font-family: ui-monospace, monospace; overflow-wrap: anywhere">b8971b8785a9f705…fd53c4a14</dd></div>
</dl>
{table(["Sample", "CPU", ">Sidecar checks", "Digests"], '<tr><th scope="row" style="font-weight: 600">0racl-lab reference</th><td>Intel Xeon, AVX2 + AVX-512</td><td class="num">25 / 25</td><td>' + pill("Match", "green") + '</td></tr>', 420, "Pilot samples")}
<p style="margin: 0; font-size: 13px" class="muted">One sample so far. Samples hold no hostname, IP address or user name.</p>
</section>
</div>'''
page("Tests.dc.html", "QGraft tests and testers", 2150, test_body, test_script)

# ------------------------------------------------------------------ existing pages: new header, fresh numbers
for fn in ["Nodes.dc.html", "Checks.dc.html", "Register.dc.html"]:
    p = os.path.join(P, fn)
    s = open(p).read()
    s = re.sub(r'<header style="border-bottom.*?</header>', lambda _: nav_html(fn if fn != "Register.dc.html" else "Nodes.dc.html"), s, count=1, flags=re.S)
    s = s.replace(".nav a{color:#15171C;text-decoration:none;padding:10px 14px;border-radius:8px}",
                  ".nav a{color:#15171C;text-decoration:none;padding:10px 12px;border-radius:8px}")
    s = re.sub(r"[\d,]+ computor attestations", fmt(E["computorAttestations"]) + " computor attestations", s)
    s = re.sub(r"(<dt>Burned in total</dt><dd[^>]*>)[\d,]+", lambda m: m.group(1) + fmt(E["burnedTotal"]), s)
    s = s.replace("over 13 epochs", f"over {EPOCH} epochs").replace("https://claude.ai/artifact/1H1Fc4njLbux2Q8FtdGQqt", CHAT_URL).replace("Chat.dc.html", CHAT_URL)
    open(p, "w").write(s)

print("built market pages in", P)

# qgraft-sim

A stepped, end-to-end simulation of **[QGraft](https://github.com/0racl-lab/qgraft)**, the proposed Qubic market for verifiable AI inference.

It runs the whole system on one laptop, with no VPS, no GPU and no Qubic node: model listing, node operators, routing, work sessions, signed receipts, settlement, peer checks, disputes, slashing, the fee split, evolution by miners, epoch payouts and governance. Every step checks its own results. Every step also checks that no QU is created or lost, and that the contract always holds what it owes.

The core is a Python copy of [`contracts/QGraft.h`](https://github.com/0racl-lab/qgraft/blob/main/contracts/QGraft.h), procedure by procedure, so a run exercises the same rules the Qubic contract would. Running it against v3 of the contract found 10 issues in the contract and 3 in its routing defaults. v4 fixes all but one. v5 made the two proposed oracles optional, v6 checks model files by sampling, v7 closes seven table-exhaustion attacks, and v8, the current version, cuts the state by two thirds and closes three execution-fee attacks; see [Findings](#findings) and [Contract versions](#contract-versions).

```
python3 run.py                  # all 15 steps against QGraft.h v8, about a minute
python3 run.py --live           # also start real HTTP nodes on localhost (step 13)
python3 run.py --contract v3    # the same run against v3, which reproduces every finding (also --legacy)
```

The last run's results are in [`reports/REPORT.md`](reports/REPORT.md) (v8, current) and [`reports/v3/REPORT.md`](reports/v3/REPORT.md) (v3, before the fixes).

## Contract versions

| Version | What it is | `--contract` |
|---|---|---|
| v3 | The sketch before this simulation; needs both oracles | `v3` |
| v4 | Fixes F1–F7, F9, F10, R1, R3; still needs both oracles | `v4` |
| v5 | v4, with ContentRead and HttpRead **optional**: both start off and shareholders switch them on by vote once the oracles are live. Until then, 451 computors each download the whole model and vote that it matches (`AttestShards`), and users put any outside data in the prompt | `v5` |
| v6 | v5, with **sampled file checks**: each epoch every computor is assigned one shard (`GetShardAssignment`) and reports it (`ReportShard`). The contract tallies at epoch end: a new model is confirmed when every shard has at least 3 confirmations, and a live model with a missing shard gets a failed check. At most 64 MiB per computor per epoch, about 31 GiB across the network, against roughly 550 GiB for one 2B-model vote in v5 | `v6` |
| v7 (current) | v6, with **table-exhaustion fixes**: rings never overwrite live entries (they look 32 slots ahead, and skip and count a check or sample if none is free), bigger rings, exited nodes and withdrawn models free their slots, and filling tables costs QU (10% of a withdrawn deposit, 25% of a submission deposit that didn't beat the champion) | `v7` |
| v8 (current) | v7, with **execution-fee fixes**: rings sized to measured peaks (state 10.7 MB → 3.8 MB), at most 4 unrevealed samples and 4 open checks per node (a node at the cap gets `ERR_BUSY` and no new sessions), a 100 QU burned fee on keeper calls, counters written only on success, and an `END_EPOCH` safety valve that refunds stranded escrow when the fee reserve runs low. Honest v8 node software reveals right after settling and peer-checks as soon as it's picked | `v8` (default) |

Step 2 shows computors confirming shards (v6: one each, tallied at epoch end), and rejecting an oversized shard and a missing one. Step 4 shows an oracle request refused while HttpRead is off, the same data sent in the prompt, then HttpRead switched on by vote. Step 10 shows computors catching a vanished shard on a live model, then ContentRead switched on by vote.

To feed a front end, `python3 export_market.py` runs steps 1–10 and writes `reports/market.json`. That file holds the models with their hosts and prices, nodes with their track records, operators, lineages, recent checks, one chat session with its receipts, and the money totals: what a marketplace page would read from the contract.

## Requirements

- Python 3.10 or newer, plus `numpy` (`pip install -r requirements.txt`)
- About 2 MB of disk. Nothing is downloaded.
- Optional: any OpenAI-compatible model server (Ollama, llama.cpp, bitnet.cpp), if you want real model text and timings

## The 15 steps

Steps 1 to 10 share one simulated network and build on each other, like a story. Steps 11 to 14 build their own networks, and step 15 audits everything.

| Step | What happens | What it proves |
|---|---|---|
| 01 Genesis | 676 computors (68 faulty), 676 contract shares, an empty contract | Starting rules and the fee split are valid; the contract starts with nothing (IPO funds are burned) |
| 02 Models | Two models are proposed with shard hashes: QGraft's own ternary model and a 25-shard 2B stand-in. Computors (v5) or [ContentRead](https://github.com/0racl-lab/qubic-oracle-designs/blob/main/designs/content-read.md) (v3/v4) confirm each shard, and a vote activates them | Oversized or missing shards never confirm; deposits come back on activation |
| 03 Nodes | One big operator with 6 nodes plus 5 small ones; they bond, pick models, set prices and capacity | Bond, hosting and price rules |
| 04 Requests | One-off questions: the exact 60/10/5/25 split, an [HttpRead](https://github.com/0racl-lab/qubic-oracle-designs/blob/main/designs/http-read.md)-backed request, and a node that never answers | Escrow, refunds, oracle snapshots, expiry penalties |
| 05 Sessions | 24 users chat with random nodes within the 25% operator cap. Replies go user to node off-chain; nodes settle signed receipt states in batches | Chat never touches the chain; nodes can't bill more than users signed; over-counting nodes get nothing |
| 06 Receipts | Settlements sample receipts; nodes reveal them with Merkle proofs | Doctored receipts fail; hiding receipts costs bond |
| 07 Checks | A cheater, a lying peer, a silent peer, a node withholding prompts, faulty computors and racing computors | Cheaters are caught and slashed, users refunded, and the catching peer paid. Outcomes come from the 451-computor quorum |
| 08 Failover | Nodes drop mid-session; users fail over; a node returns within the grace period; nodes exit | Grace-period settlement, refunds, bond release |
| 09 Evolution | Real Aigarth-style mining on the ternary model for a QPI skill (`div` and `mod`, where a zero divisor gives 0), with expected answers from compiled QPI code: hidden-test commit, miners, a cheating miner, champion re-scoring, a graft, royalties | Only seeds that beat the champion on hidden tests are grafted; cheaters' deposits are burned; seed authors earn royalties |
| 10 Economics | Dividend vote, verifier pay, a fee-split vote that should be refused | Votes are guarded; payouts are exact |
| 11 Calibrate | Times the integer engine here, and a real model if one is configured | Node speed is measured where possible, not assumed |
| 12 Scale | Discrete-event runs at 66, 300 and 600 nodes, with 3% of nodes failing and 2% cheating, plus parameter sweeps | Throughput, time to first token, failover, on-chain load, operator spread |
| 13 Live | Real HTTP nodes on localhost; one is killed mid-chat (`--live`) | The real network path and real failover time |
| 14 Exhaustion | Attacks every fixed-size table: overwriting live checks and samples, evicting live votes, blocking sessions with one long-lived session, cycling node and model slots, flooding miner submissions, squatting on node capacity. Each attack runs against v6 rules and the chosen version | v7 never loses a live entry; cycling and flooding now cost QU; idle-session eviction in node software beats squatting. v8 adds sample floods, an empty fee reserve and keeper spam (T8–T10) |
| 15 Audit | Final invariants, where every QU went, transaction counts | Nothing created, nothing lost |

Run one step with `--step N`. Steps 1 to N−1 then run quietly first, because each step depends on the state the earlier ones built.

## The QPI lineage

QGraft is a Qubic specialist, so the evolution step improves a QPI skill rather than arithmetic. The toy task is QPI's own integer semantics: contracts must use `div` and `mod` instead of `/` and `%`, and those return 0 for a zero divisor, where plain C++ would crash. Prompts look like `17/05=` and `17%00=`.

The generator never decides what's right in Python. `qgsim/engine/qpi/table.cpp` includes `div` and `mod` exactly as defined in qubic/core's `qpi.h`, is compiled with g++ or clang and run over every pair 0–99, and its output is the answer key, cached in `table.txt` with the hash of its sources. That is the README's principle in miniature: Qubic's own code, not a judge, decides what counts as an improvement.

The base model learns addition and subtraction well and `div`/`mod` only partly (about 68% and 46% on fresh problems). Over five epochs of the export run, miners graft 19 seeds, the champion improves within each epoch, and the cheating miner is rejected every time. Gains are small, as in the prototype: random seed flips nudge a model, they don't teach it a new skill quickly.

## Findings

These came out of running the simulation against QGraft.h v3. Each fix is in v4 and v5 and in the mirror, which keeps the v3 behaviour behind flags, so `--contract v3` still shows every finding. The full wording and evidence are in the [v3 report](reports/v3/REPORT.md).

| # | Finding (v3) | Fix in v4 |
|---|---|---|
| F1 | `BEGIN_EPOCH` pays its ContentRead re-check fee from money the contract owes users and nodes | Pay it from the dividend or verifier pool, or skip it |
| F2 | A node bonded at exactly the minimum is suspended by its first 1,000 QU penalty | Suspend below half of `minBond` |
| F3 | A lying peer's slash has no floor, so false disputes over cheap answers are cheap ways to load computors | Same floor as the server slash |
| F4 | Four computors can block any quorum vote by filling all 4 candidate slots with junk first | Replace the weakest candidate when full |
| F5 | `OpenSession` can send a user straight back to the node it just failed over from | `excludeNode` input (heartbeats later) |
| F6 | A suspended node can never exit, so the rest of its bond is locked forever | Allow exit from `SUSPENDED` |
| F7 | After the first epoch, `AttestEvolution` can't judge new submissions (ids restart at 0, the vote key doesn't), so evolution stalls and cheaters get deposits back | Key the vote by epoch and submission |
| F8 | Computors earn under 1 QU per attestation at these fee levels, so checks are effectively unpaid | **Still open** (economics, not code): pay per decided check, cap attestations, or set a minimum check fee |
| F9 | A proposal whose shards never verify keeps its 1 billion QU deposit forever | Let the proposer withdraw after two epochs |
| F10 | `ExitNode` pays the bond to the node's hot key, not to the operator who paid it | Return bonds to the operator |
| F11 | Found in v4: with F1's fix, the ContentRead re-check is usually skipped because the pools hold less than the fee (dividends empty them every epoch) | **Still open.** In v6, computors' sampled shard reports do the periodic check at no fee; or give availability checks their own small fee share |
| T1 | Check and sample rings overwrite live entries: at real size, the 600-node v6 run lost 12 open checks and 5 unrevealed samples in 10 minutes, and the contract's books stopped balancing | Never overwrite a live slot; look 32 ahead, skip and count if full; rings of 16,384 (v7) |
| T2 | The vote table evicts undecided votes, so tallies and "who voted" are lost and computors can vote twice | Evict only decided or stale votes; otherwise FULL (v7) |
| T3 | One long-lived session blocks every new session once the session counter wraps (129 of 192 refused in the test) | Skip ids whose slot is still open (v7) |
| T4 | Node slots are never reused: register and exit 1,024 nodes, get every bond back, and nobody can join again | Paid-out nodes become GONE and free their slot, key and host counts (v7) |
| T5 | Withdrawn proposals keep their model slot, so the 16-slot registry can be closed for free | Free the slot; burn 10% of the deposit (v7) |
| T6 | Honest-but-useless submissions fill all 256 slots each epoch for free, and computors spend ~128,000 attestations judging them | 25% of a no-gain submission's deposit is burned (v7): 64M QU per epoch to keep it up. Priced, not prevented |
| T7 | Squatting every node session slot costs ~1,000 QU per slot and locks honest users out | Node software closes idle sessions (the contract already allows it); shown working in step 14 |
| T8 | One node floods the sample table with batches it never reveals; v7 lost 68 samples to a full ring | At most 4 unrevealed samples per node; at the cap `SettleBatch` returns `ERR_BUSY` (v8) |
| T9 | If the fee reserve runs dry the contract goes dormant and escrow in open sessions and requests is stranded (1,794,000 QU in the test) | `END_EPOCH` still runs when dormant: below a threshold it refunds expired sessions and requests (v8) |
| T10 | Keeper calls (expire, finalize, reassign) are free, so spamming them drains the fee reserve at no cost | 100 QU burned per keeper call, which refills the reserve (v8) |
| R1 | 16 sessions per node is too many for a 4-slot node: p95 time to first token is 18 s, against 3 s at 6 sessions | Default `maxSessions` 6 |
| R2 | On today's Guardians layout (one operator with 45% of nodes), the 25% cap pushes load onto fewer machines | No code change; with R1 fixed the cost disappears in the v4 run. Tune the cap by vote as operators diversify |
| R3 | Offline nodes stay eligible as peers, so missed peer checks become full computor votes (about 500 transactions each) | `ReassignPeer`: the silent peer pays minFee and one more peer is tried first |

## Scale results (from the last runs)

The node profile is assumed: a Bob-class 4-core CPU running a 2B ternary model (a conservative upper bound; the planned specialist is about 500M), giving 4 parallel slots × 12.5 tokens/s = 50 tokens/s per node. Users arrive at about 60% of capacity; 3% of nodes fail and 2% cheat.

| Nodes | First token p95: v3 → v4 | Computor tx per 1,000 replies: v3 → v4 | User+node tx per 1,000 replies | Failover p50 | Wall time |
|---|---|---|---|---|---|
| 66 (today's Guardians network) | 18.2 s → **3.2 s** | 1,480 → **452** | ~890 | 10.4 s (incl. a 10 s timeout) | <1 s |
| 300 | 8.1 s → **2.3 s** | 2,252 → **549** | ~900 | 10.4 s | ~3 s |
| 600 | 8.4 s → **2.3 s** | 2,544 → **676** | ~900 | 10.4 s | ~7 s |

Throughput is the same in both versions (about 1,600, 6,900 and 13,800 tokens/s delivered; the median first token arrives in 0.35 s).

What the numbers say:
- **The chain carries money and proofs, not prompts or answers.** About 0.9 transactions per reply, mostly session open and close, settlements, reveals and peer checks. Larger batches and longer sessions bring this down.
- **The tail latency comes from routing, not raw capacity.** Sessions stay on their node, so the per-node session limit (R1) matters more than total throughput.
- **Computor load comes from disputes and silent peers.** Trying a second peer (R3) cut it by about three quarters. What computors earn for that work (F8) is still open.

## Backends

| Backend | Used for | Notes |
|---|---|---|
| `ternary` | Model 0 in steps 2–10 and 13 | QGraft's own integer-only ternary model, a tiny stand-in for the real specialist. It does addition and subtraction well and QPI's `div` and `mod` only partly, which gives evolution a QPI skill to improve. It gives bit-identical answers on any machine, so peer and computor checks re-run for real, including evolved lineages |
| `fake` (default for the 2B stand-in) | Model 1 and all of step 12 | Deterministic text and token counts derived from the input hash. Free to run, so hundreds of nodes fit on a laptop; speed comes from the node profile |
| `openai` | `--backend openai` | Any OpenAI-compatible server. Set `QGSIM_OPENAI_URL` (default `http://localhost:11434/v1`), `QGSIM_OPENAI_MODEL` (default `qwen2.5:0.5b`) and optionally `QGSIM_OPENAI_KEY`. Step 11 then measures it and step 12 uses the measured profile |

With `openai`, every node in the simulation calls the same server. Checks that compare outputs therefore usually agree, but these servers aren't guaranteed to be bit-identical, so an occasional check may disagree. Free hosted APIs such as OpenRouter's `:free` models allow about 20 requests a minute, which is too few for steps 5–10, so use a local server for those.

## How the mirror maps to QGraft.h

All 25 public procedures and the shard-assignment function of v8 are mirrored with the same inputs, return codes and money movements: `ProposeModel`, `RegisterOperator`, `RegisterNode`, `SetHosting`, `SetCapacity`, `ExitNode`, `RequestInference`, `SubmitAnswer`, `ExpireRequest`, `OpenSession`, `SettleBatch`, `RevealReceipt`, `ExpireSample`, `CloseSession`, `FinalizeSession`, `PeerCheck`, `AttestCheck`, `CommitHiddenTests`, `SubmitLineage`, `RevealHiddenTests`, `AttestChampion`, `AttestEvolution`, `ReassignPeer`, `WithdrawProposal`, `ReportShard` (v6) and `AttestShards` (v5). The same goes for the private helpers (`PickNode`, `Slash`, `SplitFee`, `OpenCheck`, `CastVote`) and for `BEGIN_EPOCH` and `END_EPOCH`.

Some parts are stand-ins:
- **Hashing:** `K12` is SHA3-256 over the same fields in the same order.
- **Signatures:** user signatures are Ed25519 (checked against the RFC 8032 test vector) in steps 1–10 and 13, and a fast keyed hash in step 12. Qubic itself uses FourQ/SchnorrQ.
- **Oracles:** ContentRead and HttpRead are local stubs with the proposed fee-and-callback shape. Fees are destroyed.
- **Storage:** the rings are real fixed-size tables indexed by id, at the contract's sizes (step 14 shrinks them to reach exhaustion quickly); other tables keep their limits.
- **Shareholder votes:** the outcome is supplied by the step, then applied in `END_EPOCH` exactly as the C++ does.

## Layout

```
run.py                  command line
qgsim/contract.py       the QGraft.h v8 mirror (v3-v7 behaviour behind flags, for --contract)
qgsim/ledger.py         QU balances, transfers, burns, conservation check
qgsim/oracles.py        ContentRead / HttpRead stand-ins
qgsim/agents.py         nodes, users, computors, miners (with planted cheaters)
qgsim/world.py          one network: time, duties, invariants
qgsim/backends.py       ternary / fake / OpenAI-compatible
qgsim/scale.py          discrete-event engine for step 12
qgsim/exhaust.py        the table-exhaustion attacks for step 14
qgsim/live.py           HTTP nodes for step 13
qgsim/merkle.py         receipt trees and proofs
qgsim/crypto.py         hashing and signatures
qgsim/engine/           QGraft's ternary model and evolve.py (vendored)
qgsim/engine/qpi/       QPI's div and mod in C++; compiled and run to produce the expected answers
tools/train_model.py    retrains the ternary base model (about a minute)
qgsim/steps/            the 15 steps
tests/                  unit tests + end-to-end runs in both modes
reports/                the last run's reports
export_market.py        snapshot for the mockup pages -> reports/market.json
site/                   the mockup pages (market/, app/), builders and dc-lite.js
```

## Mockup site

The simulation also drives two front-end mockups: **QGraft** itself, the tool developers and
computors use (writing QPI, reviewing proposals, audits, docs), and **QGraft Market** for the people
who run the network (nodes, GPU rentals, lineages, training, tests, checks). To build them as a plain static site:

```
python3 export_market.py          # simulate, write reports/market.json (about 25 s)
python3 site/build_portal.py      # market pages from that snapshot
python3 site/build_static.py      # -> _site/
python3 -m http.server -d _site   # then open http://localhost:8000
```

The output is ordinary HTML with a small script (`dc-lite.js`) for the buttons and filters. No
server code, so any static host works.

**GitHub Pages.** GitHub Pages only serves files; it can't run Python. The `site` workflow in
`.github/workflows/pages.yml` does the running: on every push to `main`, weekly, and on demand,
it runs the simulation, rebuilds the pages from the fresh snapshot and publishes them. Turn it on
once under **Settings > Pages > Source: GitHub Actions**. The site appears at
`https://0racl-lab.github.io/qgraft-sim/`, with the raw snapshot at `/market.json`.

What updates on each run: the market overview, nodes, lineages, checks and money, and the live
test generators. Fixed: the app pages' figures, and the placeholder GPU listings, datasets and
proposed generators, which say so on the page.

## Tests

```
python3 -m unittest discover -s tests
```

The tests cover the Ed25519 test vector, Merkle proofs, engine determinism, the fee split, the operator cap and the vote stall, plus full quick runs against v3 (every finding appears) and v4–v8 (the contract findings are gone; v7 also clears T1–T7, and v8 clears T1–T10). CI runs them, and a full simulation, on every push.

## Not covered yet

- Two physical machines. Live mode is localhost only; a LAN mode would follow the same HTTP shape.
- Private and confidential tiers, the Bob-node discovery path and the gateway.
- Shareholder voting itself (who votes how); only outcomes are applied.
- Real time per tick. The simulation uses 2 seconds per tick at scale.

## Author

Concept and design by 0racl-lab.

## License

Dual-licensed under MIT or Apache-2.0, at your option. See [LICENSE-MIT](LICENSE-MIT) and [LICENSE-APACHE](LICENSE-APACHE).

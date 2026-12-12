# qgraft-sim

A stepped, end-to-end simulation of **[QGraft](https://github.com/0racl-lab/qgraft)**, the proposed Qubic market for verifiable AI inference.

It runs the whole system on one laptop, with no VPS, no GPU and no Qubic node: model listing, node operators, routing, chat sessions, signed receipts, settlement, peer checks, disputes, slashing, the fee split, evolution by miners, epoch payouts and governance. Every step checks its own results. Every step also checks that no QU is created or lost, and that the contract always holds what it owes.

The core is a Python copy of [`contracts/QGraft.h`](https://github.com/0racl-lab/qgraft/blob/main/contracts/QGraft.h), procedure by procedure, so a run exercises the same rules the Qubic contract would. Running it found 10 issues in the contract and 3 in its routing defaults; see [Findings](#findings).

```
python3 run.py            # all 14 steps, about 40 seconds
python3 run.py --live     # also start real HTTP nodes on localhost (step 13)
python3 run.py --fixed    # same run with the proposed contract fixes switched on
```

The last run's results are in [`reports/REPORT.md`](reports/REPORT.md) (contract as written) and [`reports/fixed/REPORT.md`](reports/fixed/REPORT.md) (with fixes).

## Requirements

- Python 3.10 or newer, plus `numpy` (`pip install -r requirements.txt`)
- About 2 MB of disk. Nothing is downloaded.
- Optional: any OpenAI-compatible model server (Ollama, llama.cpp, bitnet.cpp), if you want real model text and timings

## The 14 steps

Steps 1 to 10 share one simulated network and build on each other, like a story. Steps 11 to 13 build their own networks, and step 14 audits everything.

| Step | What happens | What it proves |
|---|---|---|
| 01 Genesis | 676 computors (68 faulty), 676 contract shares, an empty contract | Starting rules and the fee split are valid; the contract starts with nothing (IPO funds are burned) |
| 02 Models | Two models are proposed with shard hashes: QGraft's own ternary model and a 25-shard 2B stand-in. [ContentRead](https://github.com/0racl-lab/qubic-oracle-designs/blob/main/designs/content-read.md) confirms each shard, and a vote activates them | Oversized or missing shards never confirm; oracle fees are destroyed; deposits come back on activation |
| 03 Nodes | One big operator with 6 nodes plus 5 small ones; they bond, pick models, set prices and capacity | Bond, hosting and price rules |
| 04 Requests | One-off questions: the exact 60/10/5/25 split, an [HttpRead](https://github.com/0racl-lab/qubic-oracle-designs/blob/main/designs/http-read.md)-backed request, and a node that never answers | Escrow, refunds, oracle snapshots, expiry penalties |
| 05 Sessions | 24 users chat with random nodes within the 25% operator cap. Replies go user to node off-chain; nodes settle signed receipt states in batches | Chat never touches the chain; nodes can't bill more than users signed; over-counting nodes get nothing |
| 06 Receipts | Settlements sample receipts; nodes reveal them with Merkle proofs | Doctored receipts fail; hiding receipts costs bond |
| 07 Checks | A cheater, a lying peer, a silent peer, a node withholding prompts, faulty computors and racing computors | Cheaters are caught and slashed, users refunded, and the catching peer paid. Outcomes come from the 451-computor quorum |
| 08 Failover | Nodes drop mid-session; users fail over; a node returns within the grace period; nodes exit | Grace-period settlement, refunds, bond release |
| 09 Evolution | Real Aigarth-style mining on the ternary model: hidden-test commit, miners, a cheating miner, champion re-scoring, a graft, royalties | Only seeds that beat the champion on hidden tests are grafted; cheaters' deposits are burned; seed authors earn royalties |
| 10 Economics | Dividend vote, verifier pay, a fee-split vote that should be refused | Votes are guarded; payouts are exact |
| 11 Calibrate | Times the integer engine here, and a real model if one is configured | Node speed is measured where possible, not assumed |
| 12 Scale | Discrete-event runs at 66, 300 and 600 nodes, with 3% of nodes failing and 2% cheating, plus parameter sweeps | Throughput, time to first token, failover, on-chain load, operator spread |
| 13 Live | Real HTTP nodes on localhost; one is killed mid-chat (`--live`) | The real network path and real failover time |
| 14 Audit | Final invariants, where every QU went, transaction counts | Nothing created, nothing lost |

Run one step with `--step N`. Steps 1 to N−1 then run quietly first, because each step depends on the state the earlier ones built.

## Findings

These came out of running the simulation against `QGraft.h` as written. Each F-finding has a proposed fix, implemented in the contract mirror behind a flag; `--fixed` switches them all on, and the run passes with them. The full wording and evidence are in the report.

| # | Finding | Proposed fix |
|---|---|---|
| F1 | `BEGIN_EPOCH` pays its ContentRead re-check fee from money the contract owes users and nodes | Pay it from the dividend or verifier pool, or skip it |
| F2 | A node bonded at exactly the minimum is suspended by its first 1,000 QU penalty | Suspend below half of `minBond`, or bond with headroom |
| F3 | A lying peer's slash has no floor, so false disputes over cheap answers are cheap ways to load computors | Same floor as the server slash |
| F4 | Four computors can block any quorum vote by filling all 4 candidate slots with junk first | Replace the weakest candidate when full |
| F5 | `OpenSession` can send a user straight back to the node it just failed over from | Optional `excludeNode` input; later, heartbeats |
| F6 | A suspended node can never exit, so the rest of its bond is locked forever | Allow exit from `SUSPENDED` |
| F7 | After the first epoch, `AttestEvolution` can't judge new submissions (ids restart at 0, the vote key doesn't), so evolution stalls and cheaters get deposits back | Key the vote by epoch and submission |
| F8 | Computors earn under 1 QU per attestation at these fee levels, so checks are effectively unpaid | Pay per decided check, cap attestations, or set a minimum check fee |
| F9 | A proposal whose shards never verify keeps its 1 billion QU deposit forever | Let the proposer withdraw after two epochs |
| F10 | `ExitNode` pays the bond to the node's hot key, not to the operator who paid it | Return bonds to the operator |
| R1 | 16 sessions per node is too many for a 4-slot node: p95 time to first token is 18 s, against 3 s at 6 sessions | Default `maxSessions` to about 1.5 × slots |
| R2 | On today's Guardians layout (one operator with 45% of nodes), the 25% cap pushes load onto fewer machines | Keep the cap, but tune it as operators diversify |
| R3 | Offline nodes stay eligible as peers, so missed peer checks become full computor votes (about 500 transactions each) | Pick a second peer first; penalise silent peers; heartbeats |

## Scale results (from the last run)

The node profile is assumed: a Bob-class 4-core CPU running a 2B ternary model, giving 4 parallel slots × 12.5 tokens/s = 50 tokens/s per node. Users arrive at about 60% of capacity.

| Nodes | Delivered tok/s | First token p50 / p95 | Failover p50 | User+node tx per 1,000 replies | Wall time |
|---|---|---|---|---|---|
| 66 (today's Guardians network) | ~1,600 | 0.35 s / 18 s | 10.4 s (incl. a 10 s timeout) | ~860 | <1 s |
| 300 | ~6,900 | 0.35 s / 8 s | 10.4 s | ~900 | ~3 s |
| 600 | ~13,800 | 0.35 s / 8 s | 10.4 s | ~900 | ~7 s |

What the numbers say:
- **The chain carries money and proofs, not chat.** About 0.9 transactions per reply, mostly session open and close, settlements, reveals and peer checks. Larger batches and longer sessions bring this down.
- **The tail latency comes from routing, not raw capacity.** Sessions stay on their node, so per-node session limits matter more than total throughput (R1).
- **Computor load is driven by disputes and silent peers** (R3, F8).

## Backends

| Backend | Used for | Notes |
|---|---|---|
| `ternary` | Model 0 in steps 2–10 and 13 | QGraft's own integer-only ternary model. It gives bit-identical answers on any machine, so peer and computor checks re-run for real, including evolved lineages |
| `fake` (default for the 2B stand-in) | Model 1 and all of step 12 | Deterministic text and token counts derived from the input hash. Free to run, so hundreds of nodes fit on a laptop; speed comes from the node profile |
| `openai` | `--backend openai` | Any OpenAI-compatible server. Set `QGSIM_OPENAI_URL` (default `http://localhost:11434/v1`), `QGSIM_OPENAI_MODEL` (default `qwen2.5:0.5b`) and optionally `QGSIM_OPENAI_KEY`. Step 11 then measures it and step 12 uses the measured profile |

With `openai`, every node in the simulation calls the same server. Checks that compare outputs therefore usually agree, but these servers aren't guaranteed to be bit-identical, so an occasional check may disagree. Free hosted APIs such as OpenRouter's `:free` models allow about 20 requests a minute, which is too few for steps 5–10, so use a local server for those.

## How the mirror maps to QGraft.h

All 22 public procedures are mirrored with the same inputs, return codes and money movements: `ProposeModel`, `RegisterOperator`, `RegisterNode`, `SetHosting`, `SetCapacity`, `ExitNode`, `RequestInference`, `SubmitAnswer`, `ExpireRequest`, `OpenSession`, `SettleBatch`, `RevealReceipt`, `ExpireSample`, `CloseSession`, `FinalizeSession`, `PeerCheck`, `AttestCheck`, `CommitHiddenTests`, `SubmitLineage`, `RevealHiddenTests`, `AttestChampion` and `AttestEvolution`. The same goes for the private helpers (`PickNode`, `Slash`, `SplitFee`, `OpenCheck`, `CastVote`) and for `BEGIN_EPOCH` and `END_EPOCH`.

Some parts are stand-ins:
- **Hashing:** `K12` is SHA3-256 over the same fields in the same order.
- **Signatures:** user signatures are Ed25519 (checked against the RFC 8032 test vector) in steps 1–10 and 13, and a fast keyed hash in step 12. Qubic itself uses FourQ/SchnorrQ.
- **Oracles:** ContentRead and HttpRead are local stubs with the proposed fee-and-callback shape. Fees are destroyed.
- **Storage:** fixed-size rings become dicts; capacity limits are kept where they change behaviour.
- **Shareholder votes:** the outcome is supplied by the step, then applied in `END_EPOCH` exactly as the C++ does.

## Layout

```
run.py                  command line
qgsim/contract.py       the QGraft.h mirror (+ proposed fixes behind flags)
qgsim/ledger.py         QU balances, transfers, burns, conservation check
qgsim/oracles.py        ContentRead / HttpRead stand-ins
qgsim/agents.py         nodes, users, computors, miners (with planted cheaters)
qgsim/world.py          one network: time, duties, invariants
qgsim/backends.py       ternary / fake / OpenAI-compatible
qgsim/scale.py          discrete-event engine for step 12
qgsim/live.py           HTTP nodes for step 13
qgsim/merkle.py         receipt trees and proofs
qgsim/crypto.py         hashing and signatures
qgsim/engine/           QGraft's ternary model and evolve.py (vendored)
qgsim/steps/            the 14 steps
tests/                  unit tests + end-to-end runs in both modes
reports/                the last run's reports
```

## Tests

```
python3 -m unittest discover -s tests
```

The tests cover the Ed25519 test vector, Merkle proofs, engine determinism, the fee split, the operator cap and the vote stall, plus full quick runs in both modes. CI runs them, and a full simulation, on every push.

## Not covered yet

- Two physical machines. Live mode is localhost only; a LAN mode would follow the same HTTP shape.
- Private and confidential tiers, the Bob-node discovery path and the gateway.
- Shareholder voting itself (who votes how); only outcomes are applied.
- Real time per tick. The simulation uses 2 seconds per tick at scale.

## Author

Concept and design by 0racl-lab.

## License

Dual-licensed under MIT or Apache-2.0, at your option. See [LICENSE-MIT](LICENSE-MIT) and [LICENSE-APACHE](LICENSE-APACHE).

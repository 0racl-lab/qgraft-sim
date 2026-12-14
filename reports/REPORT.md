# QGraft simulation report

Run 2026-12-14 14:00 UTC. Contract: **QGraft.h v8** (v7 + execution-fee fixes). Backend for the 2B stand-in: `fake`.

**224/224 checks passed. 2 findings.**

## Findings

Issues the simulation surfaced in `contracts/QGraft.h` (F) and in routing defaults (R). In a v3 run (`--contract v3`) these are the issues v4 fixed; in v4 and v5 runs only open ones remain.

### F8. Computors are effectively unpaid for checks at these fee levels

Found in step 10. This epoch's verifier pool was 101 QU against 1,005 attestations (about 502 per decided check, since every computor that sees the check attests until 451 agree). That is under 1 QU per attestation, so nobody is paid and the pool just carries over. The work per check is fixed while the pool scales with prices.

**Proposed fix:** Pay per decided check (split among the computors whose vote matched the outcome), cap attestations at the quorum, or set a minimum check fee. Worth modelling before the pilot.

### F11. With the F1 fix, the ContentRead re-check is usually skipped: the pools are too small

Found in step 10. The re-check was skipped in 1 epoch(s) because the dividend and verifier pools together held less than the 10,000 QU fee. Dividends empty the dividend pool at END_EPOCH, just before BEGIN_EPOCH runs, and the verifier pool is small (see F8). Paying from escrow (v3) was wrong; paying from the pools leaves it unfunded.

**Proposed fix:** Give availability checks their own small share of fees (an 'availability' bps that accrues until it covers the fee), or keep computor AttestShards votes as the periodic check even after ContentRead is live and use the oracle only for new models.

## Steps

### Step 01. Genesis: network, computors, contract

_8/8 checks, 0.0s_

- ✅ 676 computors, quorum 451
- ✅ faulty computors stay under the 225 that could block a quorum — 68 faulty
- ✅ 676 contract shares spread over shareholders
- ✅ fee split leaves room for the largest creator royalty — node 60%, verifiers 10%, royalty 10%
- ✅ contract starts with 0 QU
- ✅ QU conserved: minted = balances + burned
- ✅ no account below zero
- ✅ contract holds exactly what it owes

  - IPO proceeds are burned on Qubic, so the contract starts with nothing to spend.
  - contract: custom fixes bond_to_operator, exhaust_burn, exit_suspended, keeper_fee, node_caps, open_exclude, oracle_optional, peer_slash_floor, recheck_fee, reserve_valve, ring_guard, sampled_shards, second_peer, sessions6, slot_reuse, small_rings, suspend_half, vote_epoch_key, vote_evict, withdraw_stuck, write_on_success

### Step 02. Model listing: ProposeModel, shard checks, shareholder vote

_18/18 checks, 0.0s_

- ✅ ternary demo model proposed
- ✅ no oracle fee needed: only the deposit is held
- ✅ 2B stand-in proposed as 25 shards
- ✅ unknown licence refused and fully refunded
- ✅ underpaid proposal refused
- ✅ 676 computors each checked one assigned shard (28 shards in all) — each shard of the two real models confirmed by at least 21 computors
- ✅ epoch-end tally: the oversized and the missing shard are flagged; both stay VERIFYING
- ✅ no computor downloads more than one shard (<= 64 MiB) per epoch — max 64 MiB per computor, 31.0 GiB across the network
- ✅ both models confirmed -> CANDIDATE — 25/25 shards confirmed for the 2B stand-in
- ✅ shard over 64 MiB never confirms (stays VERIFYING)
- ✅ file nobody hosts never confirms (stays VERIFYING)
- ✅ vote activates both candidates, ignores the unverified one
- ✅ deposits returned to the proposer on activation
- ✅ 2 active models
- ✅ proposals that never verified still hold their deposits
- ✅ QU conserved: minted = balances + burned
- ✅ no account below zero
- ✅ contract holds exactly what it owes

  - shard checks by computor attestation (v5: ContentRead is off until shareholders switch it on)
  - for comparison, v5's whole-model vote moves about 551 GiB for the 2B model alone
  - model 0: qg-ternary-demo (real integer engine, bit-identical checks)
  - model 1: stand-in-2b on the 'fake' backend

### Step 03. Operators and nodes: bonds, hosting, prices, capacity

_23/23 checks, 0.0s_

- ✅ a node can't register without an operator
- ✅ operator guardian-big registered with its bond
- ✅ operator op-amber registered with its bond
- ✅ operator op-birch registered with its bond
- ✅ operator op-cedar registered with its bond
- ✅ operator op-delta registered with its bond
- ✅ operator op-elm registered with its bond
- ✅ an operator can't register twice
- ✅ node bond below the minimum is refused
- ✅ node guardian-big-n1 registered
- ✅ node op-amber-n1 registered
- ✅ node op-birch-n1 registered
- ✅ node op-cedar-n1 registered
- ✅ node op-delta-n1 registered
- ✅ node op-elm-n1 registered
- ✅ 12 nodes active
- ✅ can't host a model that isn't active
- ✅ negative price refused
- ✅ model host counts match — 2B stand-in: 12 hosts, ternary demo: 9
- ✅ bonds held = 6 operator bonds + 12 node bonds
- ✅ QU conserved: minted = balances + burned
- ✅ no account below zero
- ✅ contract holds exactly what it owes

  - new nodes start at a 50% check rate, falling by a quarter after each passed check (floor 5%)

### Step 04. Single requests: escrow, answer, fee split, HttpRead, expiry

_25/25 checks, 0.0s_

- ✅ request accepted and assigned
- ✅ node answered — 23+45= -> 068
- ✅ charge = max(minFee, ask x tokens / 1000) — 1000 QU
- ✅ unused escrow refunded to the user
- ✅ node paid 60%
- ✅ creator paid its 5% royalty
- ✅ verifier 10% held for the check or pooled
- ✅ rest burned (no lineage, so no miner royalty)
- ✅ new node's answer was sampled for a check (50% rate) — sampled=True
- ✅ peer from another operator re-ran it and agreed — {'peer_agreed': 1}
- ✅ every sampled honest answer verified by a peer — 7 peer checks
- ✅ v5: HttpRead is off until voted on, so an oracle request is refused and refunded in full
- ✅ without the oracle, the user puts the data in the prompt; it's hashed and checkable like any input
- ✅ shareholders switch HttpRead on once the oracle is live
- ✅ request waits for the oracle
- ✅ oracle reply pinned into the input, then assigned
- ✅ answered and paid — 1000 QU for 200 tokens
- ✅ HttpRead fee destroyed, not part of the split
- ✅ can't expire before the 30-tick deadline
- ✅ expired: user refunded the whole escrow — 1000 QU back, less 200 QU in keeper fees
- ✅ silent node loses minFee from its bond
- ✅ with the fix, a small penalty doesn't suspend the node
- ✅ QU conserved: minted = balances + burned
- ✅ no account below zero
- ✅ contract holds exactly what it owes

  - split of 1000 QU: node 600, verifiers 100, creator 50, burned 250

### Step 05. Sessions and routing: random nodes, operator cap, signed receipts, batch settlement

_17/17 checks, 0.5s_

- ✅ user-00 got a session
- ✅ all 24 sessions opened
- ✅ big operator (half the nodes) held to about 25% of sessions — guardian-big 5/24 = 21%; without the cap ~50%
- ✅ no node over its capacity
- ✅ opening fee split like any fee; budget held in escrow
- ✅ every reply verified and signed by its user — 144 replies
- ✅ chat itself never touches the chain; only settlements (and the checks they trigger) do — 144 replies -> 48 settlement transactions, plus 122 reveals and peer checks
- ✅ nodes paid exactly ask x settled tokens — 25,656 tokens settled for 56,341 QU
- ✅ node can't settle more tokens than the user signed
- ✅ another node can't settle someone else's session
- ✅ the same state can't be settled twice
- ✅ session lands on the cheapest node (the over-counter)
- ✅ user refuses to sign replies whose token count doesn't add up
- ✅ so the node has nothing it can settle
- ✅ QU conserved: minted = balances + burned
- ✅ no account below zero
- ✅ contract holds exactly what it owes

  - sessions per operator: guardian-big 5, op-amber 5, op-birch 5, op-cedar 3, op-delta 2, op-elm 4
  - on-chain transactions per 1,000 replies (settlements only): 333

### Step 06. Receipt sampling: random receipts revealed with Merkle proofs

_12/12 checks, 0.0s_

- ✅ settlements created samples (at least one per batch) — 2 samples
- ✅ doctored receipt fails the Merkle proof
- ✅ every sample revealed with a valid proof — {'revealed': 2}
- ✅ revealed receipts went to peer checks and passed — 2 checks, all verified
- ✅ check rate falls for nodes that keep passing — check rates now: 5%, 6.66%, 15.81%, 21.09%, 28.12%, 50%
- ✅ hider's settlement was sampled
- ✅ sample still open inside the 120-tick window
- ✅ unrevealed sample expired by a keeper
- ✅ hider loses minFee x slashMultiple per hidden receipt, burned — 50,000 QU
- ✅ QU conserved: minted = balances + burned
- ✅ no account below zero
- ✅ contract holds exactly what it owes

  - v8: all 61 samples from the sessions above were revealed as soon as they were drawn; one node now holds back its reveals so the proof check can be shown step by step

### Step 07. Checks and disputes: cheaters, lying peers, silent peers, faulty computors

_19/19 checks, 0.1s_

- ✅ user signs: it can't tell a wrong sum from a right one without running the model
- ✅ sampled receipt revealed and re-run by a peer from another operator
- ✅ peer disagreed -> computors re-ran it -> server slashed — {'server_slashed': 1}
- ✅ cheater loses at least minFee x 50 per caught answer — 50,000 QU for 1 caught answer(s) that earned it a few QU
- ✅ user refunded what it paid for the caught answer
- ✅ the peer that caught it earned half of what was left after the refund — 25,187 QU
- ✅ lying peer disputed -> computors sided with the honest server — {'server_right': 1}
- ✅ lying peer slashed — 50,000 QU
- ✅ with the fix, a lying peer loses at least minFee x 50
- ✅ check waits for the silent peer
- ✅ v4: after the 60-tick window a second peer is tried, never the server's operator — {'peer_silent': 1, 'peer_reassigned': 1}
- ✅ v4: the silent peer pays minFee
- ✅ once peers have gone quiet, computors take over and verify — {'peer_silent': 1, 'server_right': 1, 'finalized': 2}
- ✅ withheld prompt counts against the server
- ✅ 68 faulty computors (random votes) never changed an outcome
- ✅ with the vote fix, racing junk votes are pushed out and the cheater is still slashed — {'server_slashed': 2}
- ✅ QU conserved: minted = balances + burned
- ✅ no account below zero
- ✅ contract holds exactly what it owes

  - the refund covers the caught receipt only; the other receipts in that batch stay paid
  - computor attestation transactions so far: 4,199

### Step 08. Failover, grace periods and leaving the network

_19/19 checks, 0.0s_

- ✅ 3 replies signed, not yet settled (node settles every 4)
- ✅ node goes quiet: the next message gets no reply
- ✅ user closes: 120-tick grace period starts
- ✅ user is back on a working node — 1 OpenSession attempt(s)
- ✅ with the fix, OpenSession skips the node the user just left
- ✅ conversation continues on the new node
- ✅ first node returns inside the grace period and settles the 3 signed replies — paid 1253 QU
- ✅ can't finalize before the grace period ends
- ✅ finalized by a keeper: unused budget refunded to the user — 147,747 QU back
- ✅ leaver has no open sessions
- ✅ exit starts: no new work, bond held while old answers can still be checked
- ✅ bond not released early
- ✅ after the check window the whole bond comes back — 100,000,000 QU
- ✅ with the fix, the bond goes back to the operator that paid it
- ✅ the cheater from step 7 is suspended with part of its bond left — 49,999,999 QU left
- ✅ with the fix, a suspended node can exit and take what's left
- ✅ QU conserved: minted = balances + burned
- ✅ no account below zero
- ✅ contract holds exactly what it owes

  - with fix 'suspend_half' the step-7 cheater kept more than half its bond, so it's still active; slashing it once more to show a suspended exit

### Step 09. Evolution: hidden tests, miners, champion, graft, royalties

_28/28 checks, 16.3s_

- ✅ vote opens lineage 0 on the ternary model
- ✅ 451 computors agree on the hidden-test commitment
- ✅ a wrong secret can't open the hidden tests
- ✅ hidden tests revealed after submissions closed
- ✅ no submissions once the tests are public
- ✅ champion re-scored on this epoch's hidden tests — champion 54.9%
- ✅ cheater's claim didn't reproduce: rejected, deposit burned
- ✅ best verified challenger grafted onto the lineage — miner-1: +7 seeds, hidden 54.9% -> 55.0%
- ✅ new champion score recorded
- ✅ honest miners get their deposits back (75% if they didn't beat the champion, v7)
- ✅ cheater's deposit stays burned
- ✅ 451 computors agree on the hidden-test commitment
- ✅ a wrong secret can't open the hidden tests
- ✅ hidden tests revealed after submissions closed
- ✅ no submissions once the tests are public
- ✅ champion re-scored on this epoch's hidden tests — champion 58.3%
- ✅ cheater's claim didn't reproduce: rejected, deposit burned
- ✅ best verified challenger grafted onto the lineage — miner-0: +7 seeds, hidden 58.3% -> 58.5%
- ✅ new champion score recorded
- ✅ honest miners get their deposits back (75% if they didn't beat the champion, v7)
- ✅ cheater's deposit stays burned
- ✅ evolution produced a graft within the epochs run — 5 epoch(s) max
- ✅ answers from the evolved organism pass peer checks (everyone rebuilds the same weights) — {}
- ✅ 10% of lineage fees go to the royalty pool — 408 QU
- ✅ royalties paid to the seed author at epoch end — miner-0 earned 203 QU
- ✅ QU conserved: minted = balances + burned
- ✅ no account below zero
- ✅ contract holds exactly what it owes

  - generator qpi-divmod-v1: expected answers from QPI's div and mod, compiled and run (cached table) from qgsim/engine/qpi/
  - epoch 5: mining round 1
  -   miner-0: 4 seeds, claims practice score 81.93%
  -   miner-1: 7 seeds, claims practice score 82.00%
  -   miner-cheat: 5 seeds, claims practice score 99.99%
  -   miner-0: hidden 54.8%, guard ok, claim reproduced
  -   miner-1: hidden 55.0%, guard ok, claim reproduced
  -   miner-cheat: hidden 54.8%, guard ok, claim did NOT reproduce
  - lineage now 7 seeds (56 bytes) changing 14 of 102,400 weights
  - epoch 6: mining round 2
  -   miner-0: 7 seeds, claims practice score 82.31%
  -   miner-1: 6 seeds, claims practice score 82.29%
  -   miner-cheat: 5 seeds, claims practice score 99.99%
  -   miner-0: hidden 58.5%, guard ok, claim reproduced
  -   miner-1: hidden 58.1%, guard ok, claim reproduced
  -   miner-cheat: hidden 58.3%, guard ok, claim did NOT reproduce
  - lineage now 14 seeds (112 bytes) changing 30 of 102,400 weights

### Step 10. Epoch economics and governance: verifier pay, dividends, guarded votes

_15/15 checks, 0.1s_

- ✅ vote sets 20% of the burn share to go to shareholders
- ✅ vote for a 90% node share refused: no room left for creator royalties
- ✅ operator cap raised to 30% by vote
- ✅ computors attested checks this epoch — 1005 attestations, {'peer_silent': 4, 'peer_reassigned': 2, 'server_right': 2}
- ✅ dividends paid per share — 1,352 QU over 676 shares
- ✅ verifier pool split by attestation count (exact)
- ✅ pool too small to pay 1 QU per attestation: it carries over, nothing lost — 101 QU over 1,005 attestations
- ✅ with the fix, the proposer recovers deposits of models that never verified (90%, v7) — 1,800,000,000 QU back
- ✅ v6: a shard of an active model vanishes; its assigned computors report it -> failed check — 2+ computors per shard
- ✅ re-hosted next epoch: the reports confirm every shard and the count resets
- ✅ ContentRead switched on by vote: sampled reports stop and the oracle takes over when the pools can pay — skipped: pools hold 132 QU, fee 10,000
- ✅ and the contract stays exactly solvent
- ✅ QU conserved: minted = balances + burned
- ✅ no account below zero
- ✅ contract holds exactly what it owes

### Step 11. Calibrate: measure this machine and the chosen backend

_2/2 checks, 0.0s_

- ✅ ternary integer engine runs here — 100 answers in 0.02s = 6636 answers/s
- ✅ two separate engine instances give bit-identical answers

  - machine: x86_64, 2 CPU threads, Python 3.13.18
  - node profile for step 12: 4 slots x 12.5 tok/s = 50 tok/s per node, first token after 0.35s (assumed (Bob-class 4-core CPU, 2B ternary model))

### Step 12. Scale: routing at 66, 300 and 600 nodes

_18/18 checks, 14.3s_

- ✅ 66 nodes: QU conserved and contract solvent
- ✅ 66 nodes: no user turned away — 910 users, 6,672 replies
- ✅ 66 nodes: biggest operator held near the 25% cap — max share 44% with 46% of nodes
- ✅ 66 nodes: users on failed nodes got answers again elsewhere — 6/6 recovered, p50 10.4s incl. the 10s timeout
- ✅ 66 nodes: no honest, online node was ever slashed — cheaters caught 1/1 in 10 min, median 4.0 min
- ✅ 300 nodes: QU conserved and contract solvent
- ✅ 300 nodes: no user turned away — 3,863 users, 28,334 replies
- ✅ 300 nodes: biggest operator held near the 25% cap — max share 13% with 10% of nodes
- ✅ 300 nodes: users on failed nodes got answers again elsewhere — 58/58 recovered, p50 10.4s incl. the 10s timeout
- ✅ 300 nodes: no honest, online node was ever slashed — cheaters caught 6/6 in 10 min, median 4.0 min
- ✅ 600 nodes: QU conserved and contract solvent
- ✅ 600 nodes: no user turned away — 7,683 users, 56,081 replies
- ✅ 600 nodes: biggest operator held near the 25% cap — max share 6% with 5% of nodes
- ✅ 600 nodes: users on failed nodes got answers again elsewhere — 127/128 recovered, p50 10.4s incl. the 10s timeout
- ✅ 600 nodes: no honest, online node was ever slashed — cheaters caught 12/12 in 10 min, median 4.5 min
- ✅ v4: silent peers are replaced before computors step in — at 600 nodes, 128 silent peers, 46 checks needed computors
- ✅ v4: nodes default to 6 sessions
- ✅ bigger settlement batches cut on-chain transactions — 1220 -> 733 per 1,000 replies

  - 66 nodes: 1,645 tok/s delivered (capacity 3,300), first token p50 0.35s / p95 3.22s, failover p50 10.4s, 874 user+node tx and 224 computor tx per 1,000 replies, 0.4s wall
  - 300 nodes: 7,020 tok/s delivered (capacity 15,000), first token p50 0.35s / p95 2.28s, failover p50 10.4s, 881 user+node tx and 654 computor tx per 1,000 replies, 3.2s wall
  - 600 nodes: 13,937 tok/s delivered (capacity 30,000), first token p50 0.35s / p95 2.38s, failover p50 10.4s, 894 user+node tx and 456 computor tx per 1,000 replies, 7.1s wall
  - maxSessions 16: first token p95 17.97s, p99 26.03s, 1,607 tok/s
  - maxSessions  8: first token p95 7.44s, p99 10.84s, 1,630 tok/s
  - maxSessions  6: first token p95 3.22s, p99 6.95s, 1,645 tok/s
  - operator cap 25%: first token p95 3.22s, big operator share 44%
  - operator cap off: first token p95 2.78s, big operator share 46%
  - settle every  4 replies: 1220 user+node tx per 1,000 replies (1647 settlements, 1780 reveals)
  - settle every 16 replies: 739 user+node tx per 1,000 replies (658 settlements, 884 reveals)
  - settle every 64 replies: 733 user+node tx per 1,000 replies (625 settlements, 849 reveals)
  - every settlement samples at least one receipt (the sample count rounds up), so small batches keep the effective check rate well above the 5% floor; with ~8-message sessions, opening, closing and finalizing (3 transactions per session) are the other big share, so longer sessions cost less per reply

**Network sizes**

| Nodes | Operators | Delivered tok/s | Capacity tok/s | First token p50 / p95 / p99 | Reply p95 | Failovers (p50) | Cheaters caught | User+node tx / 1k replies | Computor tx / 1k replies | Wall time |
|---|---|---|---|---|---|---|---|---|---|---|
| 66 | 33 | 1,645 | 3,300 | 0.35s / 3.22s / 6.95s | 20.6s | 6/6 (10.4s) | 1/1 | 874 | 224 | 0.4s |
| 300 | 231 | 7,020 | 15,000 | 0.35s / 2.28s / 6.36s | 20.5s | 58/58 (10.4s) | 6/6 | 881 | 654 | 3.2s |
| 600 | 483 | 13,937 | 30,000 | 0.35s / 2.38s / 6.13s | 20.5s | 127/128 (10.4s) | 12/12 | 894 | 456 | 7.1s |

Node profile: 4 parallel slots x 12.5 tokens/s, first token after 0.35s (assumed (Bob-class 4-core CPU, 2B ternary model)). Load: users arrive at about 60% of capacity, send 4-12 messages each, and think ~15s between messages. Delivered throughput is below 60% because the first minutes are ramp-up.

**Sweeps on the 66-node network**

| Setting | First token p95 | p99 | Delivered tok/s | User+node tx / 1k replies | Biggest operator share |
|---|---|---|---|---|---|
| maxSessions 16 | 17.97s | 26.03s | 1,607 | 853 | 25% |
| maxSessions 8 | 7.44s | 10.84s | 1,630 | 867 | 28% |
| maxSessions 6 | 3.22s | 6.95s | 1,645 | 874 | 44% |
| operator cap 25% | 3.22s | 6.95s | 1,645 | 874 | 44% |
| operator cap off | 2.78s | 6.79s | 1,640 | 881 | 46% |
| settle every 4 replies | 2.84s | 6.51s | 1,490 | 1220 | 38% |
| settle every 16 replies | 2.68s | 6.56s | 1,555 | 739 | 42% |
| settle every 64 replies | 2.82s | 6.75s | 1,488 | 733 | 37% |

### Step 13. Live: real HTTP nodes on this machine, one killed mid-chat

_skipped, 0.0s_

Skipped: run with --live to start real HTTP nodes on localhost.

### Step 14. Table exhaustion: filling every fixed-size table on purpose

_14/14 checks, 0.9s_

- ✅ v7: no live sample or check is ever overwritten; when full they're skipped and counted — 0 samples and 35 checks skipped
- ✅ v7: the contract still holds exactly what it owes
- ✅ v6: the attack overwrites live entries (expected for the earlier rules)
- ✅ v7: live votes are never evicted; a full vote table refuses new votes until some decide — 16 attestations refused while full
- ✅ v7: one long-lived session no longer blocks new ones — 192 sessions opened
- ✅ v7: exited nodes free their slots, so a newcomer can still join — attacker filled 32 slots, cost 0 QU
- ✅ v7: withdrawn proposals free their slots, and cycling costs 10% of each deposit — 16 slots cycled for 1,600,000,000 QU
- ✅ v7: flooding the 256 submission slots with useless entries now costs QU every epoch — 256 entries cost 64,000,000 QU (25% of each deposit) and 128,311 computor attestations
- ✅ squatting every node session slot locks honest users out — 48 slots for 48,000 QU in opening fees
- ✅ node software that closes idle sessions lets honest users back in
- ✅ v8: a node holds at most 4 unrevealed samples, so nobody else's samples are skipped — 36 settlements refused (ERR_BUSY) until nodes revealed
- ✅ v8: when the reserve runs dry, END_EPOCH finalizes sessions and returns the escrow — 6 sessions finalized, 1,794,000 QU refunded
- ✅ v8: every keeper call burns the keeper fee, which refills the contract's fee reserve — 1,000 junk calls cost 100,000 QU, all of it burned into the reserve
- ✅ v7 at real size, 600 nodes: nothing live overwritten or evicted

  - v6: 80 unrevealed samples and 35 open checks overwritten; 3,500 QU of held check rewards no longer tracked
  - v6: 17 undecided votes evicted; computor 0 could vote a second time on a check it already voted on
  - v6: 129 of 192 new sessions refused because one old session was still open
  - v6: 32 slots filled and emptied at a cost of 0 QU (bonds came back); no new node can register
  - v6: all 16 model slots used; 16 withdrawn for 0 QU; no new model can be proposed
  - v6: 256 useless submissions filled the epoch, and a real miner was refused; attacker cost 0 QU; computors spent 128,311 attestations judging them
  - v7 prices this attack rather than preventing it: the slots can still be filled by someone willing to burn the deposits
  - capacity squatting is handled by node software, not the contract: nodes may close any session they host at once, so the pilot kit should evict sessions idle for more than a few minutes
  - v7: one node that never reveals holds 14 unrevealed samples in a table of 32; 68 of everyone's samples were skipped
  - v7: with the fee reserve empty, 1,794,000 QU of users' escrow stays held (of 1,794,000)
  - v7: 1,000 junk keeper calls cost the caller 0 QU
  - at real table sizes, the 600-node scale run (v8) overwrote 0 live checks and 0 live samples, evicted 0 live votes, and skipped 0 checks and 0 samples

### Step 15. Audit: every QU accounted for

_6/6 checks, 0.0s_

- ✅ QU conserved: minted = balances + burned
- ✅ no account below zero
- ✅ contract holds exactly what it owes
- ✅ net changes sum to zero (nothing created, nothing lost)
- ✅ every open sample is resolved or still inside its window
- ✅ no check left undecided

  -          operators: -1,650,000,001 QU
  -     model proposer: -200,000,000 QU
  -   users and others: -5,168,829 QU
  -             miners: -2,499,594 QU
  -     model creators: +1,150 QU
  -       shareholders: +1,352 QU
  -              nodes: +218,725 QU
  -             burned: +252,730,626 QU
  -    contract (held): +1,604,716,571 QU
  - 12,061 user/node/keeper transactions, 11,573 computor attestations
  - burned 252,730,626 QU in total, of which 50,306,001 from slashed bonds and 10,000 oracle fees

**Where the money went (net change per group, QU)**

| Group | Net |
|---|---|
| operators | -1,650,000,001 |
| model proposer | -200,000,000 |
| users and others | -5,168,829 |
| miners | -2,499,594 |
| model creators | +1,150 |
| shareholders | +1,352 |
| nodes | +218,725 |
| burned | +252,730,626 |
| contract (held) | +1,604,716,571 |

**Transactions by procedure**

| Procedure | Count |
|---|---|
| AttestCheck | 4,528 |
| AttestEvolution | 3,002 |
| ReportShard | 2,028 |
| CommitHiddenTests | 1,008 |
| AttestChampion | 1,007 |
| PeerCheck | 106 |
| RevealReceipt | 101 |
| SettleBatch | 81 |
| OpenSession | 43 |
| SetHosting | 35 |
| RequestInference | 17 |
| SubmitAnswer | 15 |
| RegisterNode | 14 |
| SetCapacity | 12 |
| FinalizeSession | 12 |
| CloseSession | 11 |
| SubmitLineage | 8 |
| RegisterOperator | 7 |
| ProposeModel | 6 |
| ReassignPeer | 6 |
| ExitNode | 5 |
| RevealHiddenTests | 4 |
| ExpireRequest | 2 |
| WithdrawProposal | 2 |
| ExpireSample | 1 |
| computor attestations | 11,573 |

## What this does and doesn't show

- The contract mirror follows QGraft.h procedure by procedure, but it is Python, not the compiled contract. K12 and signatures are stand-ins (SHA3-256, Ed25519 or a fast keyed hash).
- Timing at scale comes from the node profile, not from real machines; step 11 measures a real model when one is configured, and step 13 measures the real HTTP path on this machine.
- Oracles are local stubs with the proposed fee and callback shape.
- Money is exact: every step checks that QU is conserved and that the contract holds what it owes.

# QGraft simulation report

Run 2026-12-14 14:00 UTC. Contract: **QGraft.h v3** (before the fixes). Backend for the 2B stand-in: `fake`.

**196/196 checks passed. 23 findings.**

## Findings

Issues the simulation surfaced in `contracts/QGraft.h` (F) and in routing defaults (R). In a v3 run (`--contract v3`) these are the issues v4 fixed; in v4 and v5 runs only open ones remain.

### F1. BEGIN_EPOCH pays its ContentRead re-check fee out of money the contract owes

Found in step 02. After the first epoch with active models, the contract holds 10,000 QU less than its escrow, bonds and pools add up to. QGraft.h says the fee is 'topped up from the dividend share by vote', but nothing moves that money, so each epoch's re-check is paid from users' escrow and nodes' bonds.

**Proposed fix:** Take the fee from dividendPool, then verifierPool, and skip the re-check when they can't cover it (implemented here as fix 'recheck_fee').

### F2. A node bonded at exactly the minimum is suspended by its first penalty

Found in step 04. One missed answer cost 1,000 QU (0.0010% of the bond) and dropped the bond below minBond, so the node was suspended and gets no new sessions until it tops up. Every node registered at the minimum is one small penalty away from suspension.

**Proposed fix:** Suspend below a lower threshold (e.g. half of minBond), or tell operators to bond with headroom. The pilot guide should say this either way.

### F3. A lying peer's penalty has no floor; a wrong server's does

Found in step 07. A peer that falsely disputed an honest 3-QU answer lost 150 QU (charged x 50), while a server caught cheating loses at least 50,000. Each false dispute forces a full computor vote (451+ transactions), so lying about cheap answers is a cheap way to load the computors.

**Proposed fix:** Give the peer slash the same floor as the server slash: max(charged x slashMultiple, minFee x slashMultiple).

### F4. Four computors can block any quorum vote by filling the 4 candidate slots first

Found in step 07. CastVote keeps at most 4 distinct candidate values. If 4 computors attest 4 different junk values before anyone else, every honest vote is 'recorded, but can't win', so the check never decides: the cheater keeps its bond, the user gets no refund, and the held reward is stuck. The same applies to hidden-test commits, champion scores and evolution votes.

**Proposed fix:** When all candidates are taken, replace the one with the fewest votes (oldest first). Honest votes then always get a slot; implemented here as fix 'vote_evict'.

### F5. OpenSession can hand a user straight back to the node it just failed over from

Found in step 08. The contract can't know a node is offline, so it stays eligible whenever it has a free slot: in 200 trial picks the dead node came back 14 times (~1 in 10). Each bad pick costs the user a transaction and locks that session's budget for the 120-tick grace period.

**Proposed fix:** Add an optional excludeNode input to OpenSession (implemented here as fix 'open_exclude'); longer term, let nodes publish a heartbeat that PickNode can respect.

### F6. A suspended node's remaining bond is locked forever

Found in step 08. ExitNode only starts from ACTIVE. A node suspended after a penalty can top up and rejoin, but it can never leave: here 99,950,000 QU is stuck. Operators who make one mistake and decide to stop lose the rest of their bond.

**Proposed fix:** Let ExitNode also start from SUSPENDED (same check window before release); implemented here as fix 'exit_suspended'.

### F7. After the first epoch, AttestEvolution can't judge new submissions

Found in step 09. Submission ids restart at 0 every epoch, but CastVote keys the evolution vote by submissionId alone. Epoch 2's submission 0 finds epoch 1's decided vote and gets WRONG_STATE, so nothing is verified or grafted until the 2,048-slot vote ring wraps, and cheaters' deposits are returned as 'unjudged'. Evolution stalls after its first epoch.

**Proposed fix:** Key the vote by epoch and submission (subjectId = epoch * 65536 + submissionId), as CommitHiddenTests and AttestChampion already do; implemented here as fix 'vote_epoch_key'.

### F8. Computors are effectively unpaid for checks at these fee levels

Found in step 10. This epoch's verifier pool was 1,380 QU against 6,356 attestations (about 454 per decided check, since every computor that sees the check attests until 451 agree). That is under 1 QU per attestation, so nobody is paid and the pool just carries over. The work per check is fixed while the pool scales with prices.

**Proposed fix:** Pay per decided check (split among the computors whose vote matched the outcome), cap attestations at the quorum, or set a minimum check fee. Worth modelling before the pilot.

### F9. A proposal whose shards never verify keeps its deposit forever

Found in step 02. 2 proposals here (an oversized shard, a file nobody hosts) stay VERIFYING with 2,000,000,000 QU of deposits held. No procedure returns or burns them, and their ContentRead queries are never retried, so the money is locked and the model slot (16 maximum) is used up.

**Proposed fix:** Let the proposer withdraw after a few epochs if the model is still VERIFYING or a CANDIDATE nobody voted in (minus fees already destroyed), or let a shareholder vote reject and free it.

### F10. ExitNode pays the bond to the node's key, not to the operator who paid it

Found in step 08. The operator paid this node's 100,000,000 QU bond, but ExitNode sent it to the node key. That key signs settlements and reveals, so it lives on the machine (a hot key). Anyone who steals it can call ExitNode, wait out the check window and walk off with the bond.

**Proposed fix:** Return the bond to the operator's key, and let only the operator start or finish an exit; implemented here as fix 'bond_to_operator'.

### R1. The default of 16 sessions per node is more than a 4-slot node can serve quickly

Found in step 12. On 66 nodes, p95 time to first token is 18.23s with maxSessions 16 and 3.22s with 6, at the same throughput. Sessions stay on their node, so a node that accepts too many builds a queue while others sit idle.

**Proposed fix:** Default maxSessions to about 1.5 x the node's parallel slots, and have the pilot kit set it from a measured benchmark (SetCapacity already exists).

### R2. On today's Guardians layout the 25% operator cap costs latency

Found in step 12. One operator runs 46% of nodes. Capping it at 25% of sessions pushes the rest onto fewer machines: p95 first token 18.23s with the cap vs 11.23s without. At 300+ nodes the effect disappears.

**Proposed fix:** Keep the cap (it protects checks and resilience) but let shareholders tune it as operators diversify, or combine it with R1 so capped operators' spare capacity isn't wasted.

### R3. Offline nodes stay eligible as peers, so missed peer checks become full computor votes

Found in step 12. At 600 nodes, 104 of 164 computor-decided checks happened only because the chosen peer had gone offline. Each costs about 500 attestation transactions, which is most of the 2,680 computor transactions per 1,000 replies.

**Proposed fix:** When a peer misses its window, pick a second peer before falling back to computors; penalise silent peers lightly (the TODO in AttestCheck); and let nodes publish a heartbeat so PickNode skips nodes that have gone quiet (also fixes F5).

### T1. Check and sample rings overwrite live entries

Found in step 14. With rings of 64, 80 unrevealed samples and 35 open checks were overwritten. At real size (4,096 slots) a 600-node network creates about 11,000 checks and samples every 10 minutes, so the rings wrap every few minutes; most entries have resolved by then, but those still inside the 4-minute reveal or 20-minute dispute window are lost (the scale run's count is in this step's notes). A node escapes its reveal, a dispute vanishes, the user's refund is lost, and held check rewards drop out of the accounting (3,500 QU here).

**Proposed fix:** Never overwrite a live slot: look up to 32 ids ahead for a free one, skip (and count) the check or sample if none, and size the rings for traffic (v7: 16,384).

### T2. The vote table evicts undecided votes

Found in step 14. With 24 disputes part-way through their votes and a small vote table, 17 live votes were evicted. Their tallies and the record of who voted are lost, so computors can vote again and a dispute may never reach 451.

**Proposed fix:** Evict only decided or stale votes; if none is free nearby, refuse with FULL (v7).

### T3. One long-lived session blocks every new session when the counter wraps

Found in step 14. OpenSession refused 129 of 192 sessions: the next slot belonged to a session opened earlier for the maximum duration. At real size the 8,192-slot ring wraps in about 10 minutes at 600 nodes, and a session may stay open for 200,000 ticks.

**Proposed fix:** Skip ids whose slot is still open (v7).

### T4. Node slots are never reused, so register-and-exit fills the table for free

Found in step 14. An operator filled all 32 slots, exited every node and got every bond back (net cost 3,200,000,000 QU). After that no node can ever register (real limit: 1,024).

**Proposed fix:** Mark paid-out nodes GONE and reuse their slots, keys and host counts (v7).

### T5. Withdrawn proposals keep their model slot, so the registry can be closed for free

Found in step 14. Proposing 16 junk models and withdrawing them two epochs later cost 16,000,160,000 QU, yet every model slot stays used and no real model can be proposed again.

**Proposed fix:** Free the slot on withdrawal and burn 10% of the deposit (v7).

### T6. Honest-but-useless submissions fill all 256 slots for free

Found in step 14. 256 submissions with true claims and no improvement were verified and refunded in full, a real miner was refused, and computors spent 128,397 attestations judging junk.

**Proposed fix:** Burn 25% of the deposit of any verified submission that didn't beat the champion (v7). This prices the attack, it doesn't stop it; shareholders can raise the deposit by vote if it happens.

### T7. Node session slots can be squatted cheaply

Found in step 14. Opening 128 sessions cost 128,000 QU in fees and locked every honest user out. The contract already lets a node close any session it hosts at once.

**Proposed fix:** Ship idle-session eviction in the node software (pilot kit); optionally add a small minimum budget per session.

### T8. One node can fill the sample table and push out everyone else's samples

Found in step 14. A node that settles after every reply and never reveals held 11 unrevealed samples in a table of 32; 0 samples were skipped, so those answers were never checked. The large v7 tables only make this slower, and they make the contract's state expensive to digest every tick.

**Proposed fix:** Cap each node at 4 unrevealed samples and 4 open checks: at the cap it can't settle or take new work until they resolve (v8). The tables can then shrink to about a third of v7's size.

### T9. If the execution fee reserve runs out, users' escrow is stranded

Found in step 14. Qubic stops running a contract's user procedures when its fee reserve is empty, so nobody can finalize a session: 1,794,000 QU stayed held here. END_EPOCH still runs.

**Proposed fix:** In END_EPOCH, when the reserve is low, finalize sessions past their grace period or expiry and refund overdue requests (v8). Report the reserve in GetInfo.

### T10. Keeper calls are free, so junk calls drain the fee reserve at no cost

Found in step 14. 1,000 calls to ExpireSample for samples that don't exist cost the caller nothing. Qubic has no transaction fees, and the contract pays execution time for every call.

**Proposed fix:** Keeper procedures (ExpireRequest, ExpireSample, FinalizeSession, ReassignPeer) take a small fee and burn it, which refills the contract's own reserve (v8: 100 QU, variable 19).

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
- ✅ contract balance = what it owes, minus only the BEGIN_EPOCH re-check fees — shortfall 0 QU

  - IPO proceeds are burned on Qubic, so the contract starts with nothing to spend.
  - contract: QGraft.h v3 (before the fixes)

### Step 02. Model listing: ProposeModel, shard checks, shareholder vote

_15/15 checks, 0.0s_

- ✅ ternary demo model proposed
- ✅ ContentRead fee is destroyed, not paid to anyone
- ✅ 2B stand-in proposed as 25 shards
- ✅ unknown licence refused and fully refunded
- ✅ underpaid proposal refused
- ✅ both models confirmed -> CANDIDATE — 25/25 shards confirmed for the 2B stand-in
- ✅ shard over 64 MiB never confirms (stays VERIFYING)
- ✅ file nobody hosts never confirms (stays VERIFYING)
- ✅ vote activates both candidates, ignores the unverified one
- ✅ deposits returned to the proposer on activation
- ✅ 2 active models
- ✅ proposals that never verified still hold their deposits
- ✅ QU conserved: minted = balances + burned
- ✅ no account below zero
- ✅ contract balance = what it owes, minus only the BEGIN_EPOCH re-check fees — shortfall 10,000 QU

  - shard checks by the ContentRead oracle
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
- ✅ contract balance = what it owes, minus only the BEGIN_EPOCH re-check fees — shortfall 10,000 QU

  - new nodes start at a 50% check rate, falling by a quarter after each passed check (floor 5%)

### Step 04. Single requests: escrow, answer, fee split, HttpRead, expiry

_22/22 checks, 0.0s_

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
- ✅ request waits for the oracle
- ✅ oracle reply pinned into the input, then assigned
- ✅ answered and paid — 1000 QU for 200 tokens
- ✅ HttpRead fee destroyed, not part of the split
- ✅ can't expire before the 30-tick deadline
- ✅ expired: user refunded the whole escrow — 1000 QU back
- ✅ silent node loses minFee from its bond
- ✅ operator tops up the bond; node active again
- ✅ QU conserved: minted = balances + burned
- ✅ no account below zero
- ✅ contract balance = what it owes, minus only the BEGIN_EPOCH re-check fees — shortfall 10,000 QU

  - split of 1000 QU: node 600, verifiers 100, creator 50, burned 250

### Step 05. Sessions and routing: random nodes, operator cap, signed receipts, batch settlement

_17/17 checks, 0.5s_

- ✅ user-00 got a session
- ✅ all 24 sessions opened
- ✅ big operator (half the nodes) held to about 25% of sessions — guardian-big 5/24 = 21%; without the cap ~50%
- ✅ no node over its capacity
- ✅ opening fee split like any fee; budget held in escrow
- ✅ every reply verified and signed by its user — 144 replies
- ✅ chat itself never touches the chain; only settlements (and the checks they trigger) do — 144 replies -> 48 settlement transactions
- ✅ nodes paid exactly ask x settled tokens — 25,656 tokens settled for 56,341 QU
- ✅ node can't settle more tokens than the user signed
- ✅ another node can't settle someone else's session
- ✅ the same state can't be settled twice
- ✅ session lands on the cheapest node (the over-counter)
- ✅ user refuses to sign replies whose token count doesn't add up
- ✅ so the node has nothing it can settle
- ✅ QU conserved: minted = balances + burned
- ✅ no account below zero
- ✅ contract balance = what it owes, minus only the BEGIN_EPOCH re-check fees — shortfall 10,000 QU

  - sessions per operator: guardian-big 5, op-amber 5, op-birch 5, op-cedar 3, op-delta 2, op-elm 4
  - on-chain transactions per 1,000 replies (settlements only): 333

### Step 06. Receipt sampling: random receipts revealed with Merkle proofs

_12/12 checks, 0.0s_

- ✅ settlements created samples (at least one per batch) — 72 samples
- ✅ doctored receipt fails the Merkle proof
- ✅ every sample revealed with a valid proof — {'revealed': 72, 'peer_agreed': 72}
- ✅ revealed receipts went to peer checks and passed — 72 checks, all verified
- ✅ check rate falls for nodes that keep passing — check rates now: 5%, 8.88%, 21.09%, 28.12%, 50%
- ✅ hider's settlement was sampled
- ✅ sample still open inside the 120-tick window
- ✅ unrevealed sample expired by a keeper
- ✅ hider loses minFee x slashMultiple per hidden receipt, burned — 50,000 QU
- ✅ QU conserved: minted = balances + burned
- ✅ no account below zero
- ✅ contract balance = what it owes, minus only the BEGIN_EPOCH re-check fees — shortfall 10,000 QU

  - the hider was bonded at the minimum, so it is now suspended (see F2)

### Step 07. Checks and disputes: cheaters, lying peers, silent peers, faulty computors

_16/16 checks, 0.1s_

- ✅ user signs: it can't tell a wrong sum from a right one without running the model
- ✅ sampled receipt revealed and re-run by a peer from another operator
- ✅ peer disagreed -> computors re-ran it -> server slashed — {'revealed': 1, 'peer_disputed': 1, 'server_slashed': 1}
- ✅ cheater loses at least minFee x 50 per caught answer — 50,000 QU for 1 caught answer(s) that earned it a few QU
- ✅ user refunded what it paid for the caught answer
- ✅ the peer that caught it earned half of what was left after the refund — 25,187 QU
- ✅ lying peer disputed -> computors sided with the honest server — {'revealed': 1, 'peer_disputed': 1, 'server_right': 1}
- ✅ lying peer slashed — 150 QU
- ✅ check waits for the silent peer
- ✅ once peers have gone quiet, computors take over and verify — {'peer_silent': 1, 'server_right': 1}
- ✅ withheld prompt counts against the server
- ✅ 68 faulty computors (random votes) never changed an outcome
- ✅ 4 racing computors can stall a dispute (QGraft.h keeps only 4 candidate values) — 1 check(s) can no longer be decided
- ✅ QU conserved: minted = balances + burned
- ✅ no account below zero
- ✅ contract balance = what it owes, minus only the BEGIN_EPOCH re-check fees — shortfall 10,000 QU

  - the refund covers the caught receipt only; the other receipts in that batch stay paid
  - v3: silent peers aren't penalised (a TODO); their reward goes back to the verifier pool
  - computor attestation transactions so far: 3,194

### Step 08. Failover, grace periods and leaving the network

_17/17 checks, 0.0s_

- ✅ 3 replies signed, not yet settled (node settles every 4)
- ✅ node goes quiet: the next message gets no reply
- ✅ user closes: 120-tick grace period starts
- ✅ user is back on a working node — 1 OpenSession attempt(s)
- ✅ conversation continues on the new node
- ✅ first node returns inside the grace period and settles the 3 signed replies — paid 1201 QU
- ✅ can't finalize before the grace period ends
- ✅ finalized by a keeper: unused budget refunded to the user — 147,799 QU back
- ✅ leaver has no open sessions
- ✅ exit starts: no new work, bond held while old answers can still be checked
- ✅ bond not released early
- ✅ after the check window the whole bond comes back — 100,000,000 QU
- ✅ the cheater from step 7 is suspended with part of its bond left — 99,950,000 QU left
- ✅ QGraft.h: a suspended node can't start exiting
- ✅ QU conserved: minted = balances + burned
- ✅ no account below zero
- ✅ contract balance = what it owes, minus only the BEGIN_EPOCH re-check fees — shortfall 10,000 QU

### Step 09. Evolution: hidden tests, miners, champion, graft, royalties

_28/28 checks, 18.9s_

- ✅ vote opens lineage 0 on the ternary model
- ✅ 451 computors agree on the hidden-test commitment
- ✅ a wrong secret can't open the hidden tests
- ✅ hidden tests revealed after submissions closed
- ✅ no submissions once the tests are public
- ✅ champion re-scored on this epoch's hidden tests — champion 55.9%
- ✅ cheater's claim didn't reproduce: rejected, deposit burned
- ✅ no challenger beat the champion on hidden tests: nothing grafted
- ✅ honest miners get their deposits back
- ✅ cheater's deposit stays burned
- ✅ 451 computors agree on the hidden-test commitment
- ✅ a wrong secret can't open the hidden tests
- ✅ hidden tests revealed after submissions closed
- ✅ no submissions once the tests are public
- ✅ champion re-scored on this epoch's hidden tests — champion 55.5%
- ✅ QGraft.h: computors can't attest this epoch's submissions (vote already decided last epoch) — 3 submission(s) refused
- ✅ cheater's claim didn't reproduce: rejected, deposit burned
- ✅ best verified challenger grafted onto the lineage — miner-0: +6 seeds, hidden 55.5% -> 56.4%
- ✅ new champion score recorded
- ✅ honest miners get their deposits back
- ✅ cheater's deposit stays burned
- ✅ evolution produced a graft within the epochs run — 5 epoch(s) max
- ✅ answers from the evolved organism pass peer checks (everyone rebuilds the same weights) — {'revealed': 8, 'peer_agreed': 8}
- ✅ 10% of lineage fees go to the royalty pool — 408 QU
- ✅ royalties paid to the seed author at epoch end — miner-0 earned 408 QU
- ✅ QU conserved: minted = balances + burned
- ✅ no account below zero
- ✅ contract balance = what it owes, minus only the BEGIN_EPOCH re-check fees — shortfall 50,000 QU

  - generator qpi-divmod-v1: expected answers from QPI's div and mod, compiled and run (cached table) from qgsim/engine/qpi/
  - epoch 3: mining round 1
  -   miner-0: 4 seeds, claims practice score 81.93%
  -   miner-1: 7 seeds, claims practice score 82.00%
  -   miner-cheat: 5 seeds, claims practice score 99.99%
  -   miner-0: hidden 55.9%, guard ok, claim reproduced
  -   miner-1: hidden 55.5%, guard ok, claim reproduced
  -   miner-cheat: hidden 55.9%, guard ok, claim did NOT reproduce
  - epoch 4: mining round 2
  -   miner-0: 6 seeds, claims practice score 82.13%
  -   miner-1: 6 seeds, claims practice score 82.20%
  -   miner-cheat: 5 seeds, claims practice score 99.99%
  - switching on fix 'vote_epoch_key' from here so the rest of the flow can be shown
  -   miner-0: hidden 56.4%, guard ok, claim reproduced
  -   miner-1: hidden 56.1%, guard ok, claim reproduced
  -   miner-cheat: hidden 55.5%, guard ok, claim did NOT reproduce
  - lineage now 6 seeds (48 bytes) changing 14 of 102,400 weights

### Step 10. Epoch economics and governance: verifier pay, dividends, guarded votes

_11/11 checks, 0.1s_

- ✅ vote sets 20% of the burn share to go to shareholders
- ✅ vote for a 90% node share refused: no room left for creator royalties
- ✅ operator cap raised to 30% by vote
- ✅ computors attested checks this epoch — 6356 attestations, {'peer_silent': 14, 'server_right': 14}
- ✅ dividends paid per share — 1,352 QU over 676 shares
- ✅ verifier pool split by attestation count (exact)
- ✅ pool too small to pay 1 QU per attestation: it carries over, nothing lost — 1,380 QU over 6,356 attestations
- ✅ F1 shortfall grows by one ContentRead fee per epoch — 7 epochs x 10,000 QU
- ✅ QU conserved: minted = balances + burned
- ✅ no account below zero
- ✅ contract balance = what it owes, minus only the BEGIN_EPOCH re-check fees — shortfall 70,000 QU

### Step 11. Calibrate: measure this machine and the chosen backend

_2/2 checks, 0.0s_

- ✅ ternary integer engine runs here — 100 answers in 0.01s = 7112 answers/s
- ✅ two separate engine instances give bit-identical answers

  - machine: x86_64, 2 CPU threads, Python 3.13.18
  - node profile for step 12: 4 slots x 12.5 tok/s = 50 tok/s per node, first token after 0.35s (assumed (Bob-class 4-core CPU, 2B ternary model))

### Step 12. Scale: routing at 66, 300 and 600 nodes

_16/16 checks, 14.7s_

- ✅ 66 nodes: QU conserved and contract solvent
- ✅ 66 nodes: no user turned away — 910 users, 6,456 replies
- ✅ 66 nodes: biggest operator held near the 25% cap — max share 25% with 46% of nodes
- ✅ 66 nodes: users on failed nodes got answers again elsewhere — 7/7 recovered, p50 10.4s incl. the 10s timeout
- ✅ 66 nodes: no honest, online node was ever slashed — cheaters caught 1/1 in 10 min, median 6.5 min
- ✅ 300 nodes: QU conserved and contract solvent
- ✅ 300 nodes: no user turned away — 3,863 users, 28,042 replies
- ✅ 300 nodes: biggest operator held near the 25% cap — max share 13% with 10% of nodes
- ✅ 300 nodes: users on failed nodes got answers again elsewhere — 75/77 recovered, p50 10.4s incl. the 10s timeout
- ✅ 300 nodes: no honest, online node was ever slashed — cheaters caught 6/6 in 10 min, median 4.0 min
- ✅ 600 nodes: QU conserved and contract solvent
- ✅ 600 nodes: no user turned away — 7,683 users, 55,404 replies
- ✅ 600 nodes: biggest operator held near the 25% cap — max share 5% with 5% of nodes
- ✅ 600 nodes: users on failed nodes got answers again elsewhere — 200/206 recovered, p50 10.4s incl. the 10s timeout
- ✅ 600 nodes: no honest, online node was ever slashed — cheaters caught 11/12 in 10 min, median 4.0 min
- ✅ bigger settlement batches cut on-chain transactions — 1216 -> 733 per 1,000 replies

  - 66 nodes: 1,599 tok/s delivered (capacity 3,300), first token p50 0.35s / p95 18.23s, failover p50 10.4s, 860 user+node tx and 1480 computor tx per 1,000 replies, 0.4s wall
  - 300 nodes: 6,923 tok/s delivered (capacity 15,000), first token p50 0.35s / p95 8.06s, failover p50 10.4s, 898 user+node tx and 2270 computor tx per 1,000 replies, 3.1s wall
  - 600 nodes: 13,768 tok/s delivered (capacity 30,000), first token p50 0.35s / p95 8.39s, failover p50 10.4s, 895 user+node tx and 2680 computor tx per 1,000 replies, 7.3s wall
  - maxSessions 16: first token p95 18.23s, p99 27.14s, 1,599 tok/s
  - maxSessions  8: first token p95 7.37s, p99 11.02s, 1,630 tok/s
  - maxSessions  6: first token p95 3.22s, p99 6.95s, 1,645 tok/s
  - operator cap 25%: first token p95 18.23s, big operator share 25%
  - operator cap off: first token p95 11.23s, big operator share 51%
  - settle every  4 replies: 1216 user+node tx per 1,000 replies (1575 settlements, 1729 reveals)
  - settle every 16 replies: 749 user+node tx per 1,000 replies (642 settlements, 920 reveals)
  - settle every 64 replies: 733 user+node tx per 1,000 replies (590 settlements, 844 reveals)
  - every settlement samples at least one receipt (the sample count rounds up), so small batches keep the effective check rate well above the 5% floor; with ~8-message sessions, opening, closing and finalizing (3 transactions per session) are the other big share, so longer sessions cost less per reply

**Network sizes**

| Nodes | Operators | Delivered tok/s | Capacity tok/s | First token p50 / p95 / p99 | Reply p95 | Failovers (p50) | Cheaters caught | User+node tx / 1k replies | Computor tx / 1k replies | Wall time |
|---|---|---|---|---|---|---|---|---|---|---|
| 66 | 33 | 1,599 | 3,300 | 0.35s / 18.23s / 27.14s | 31.5s | 7/7 (10.4s) | 1/1 | 860 | 1480 | 0.4s |
| 300 | 231 | 6,923 | 15,000 | 0.35s / 8.06s / 15.08s | 22.3s | 75/77 (10.4s) | 6/6 | 898 | 2270 | 3.1s |
| 600 | 483 | 13,768 | 30,000 | 0.35s / 8.39s / 15.23s | 22.8s | 200/206 (10.4s) | 11/12 | 895 | 2680 | 7.3s |

Node profile: 4 parallel slots x 12.5 tokens/s, first token after 0.35s (assumed (Bob-class 4-core CPU, 2B ternary model)). Load: users arrive at about 60% of capacity, send 4-12 messages each, and think ~15s between messages. Delivered throughput is below 60% because the first minutes are ramp-up.

**Sweeps on the 66-node network**

| Setting | First token p95 | p99 | Delivered tok/s | User+node tx / 1k replies | Biggest operator share |
|---|---|---|---|---|---|
| maxSessions 16 | 18.23s | 27.14s | 1,599 | 860 | 25% |
| maxSessions 8 | 7.37s | 11.02s | 1,630 | 891 | 27% |
| maxSessions 6 | 3.22s | 6.95s | 1,645 | 889 | 44% |
| operator cap 25% | 18.23s | 27.14s | 1,599 | 860 | 25% |
| operator cap off | 11.23s | 17.77s | 1,653 | 876 | 51% |
| settle every 4 replies | 14.32s | 23.32s | 1,435 | 1216 | 26% |
| settle every 16 replies | 15.22s | 25.02s | 1,528 | 749 | 26% |
| settle every 64 replies | 15.44s | 23.3s | 1,456 | 733 | 25% |

### Step 13. Live: real HTTP nodes on this machine, one killed mid-chat

_skipped, 0.0s_

Skipped: run with --live to start real HTTP nodes on localhost.

### Step 14. Table exhaustion: filling every fixed-size table on purpose

_3/3 checks, 0.5s_

- ✅ v3: the attack overwrites live entries (expected for the earlier rules)
- ✅ squatting every node session slot locks honest users out — 128 slots for 128,000 QU in opening fees
- ✅ node software that closes idle sessions lets honest users back in

  - v3: 80 unrevealed samples and 35 open checks overwritten; 3,500 QU of held check rewards no longer tracked
  - v3: 17 undecided votes evicted; computor 0 could vote a second time on a check it already voted on
  - v3: 129 of 192 new sessions refused because one old session was still open
  - v3: 32 slots filled and emptied at a cost of 3,200,000,000 QU (bonds came back); no new node can register
  - v3: all 16 model slots used; 0 withdrawn for 16,000,160,000 QU; no new model can be proposed
  - v3: 256 useless submissions filled the epoch, and a real miner was refused; attacker cost 0 QU; computors spent 128,397 attestations judging them
  - capacity squatting is handled by node software, not the contract: nodes may close any session they host at once, so the pilot kit should evict sessions idle for more than a few minutes
  - v3: one node that never reveals holds 11 unrevealed samples in a table of 32; 0 of everyone's samples were skipped
  - v3: with the fee reserve empty, 1,794,000 QU of users' escrow stays held (of 1,794,000)
  - v3: 1,000 junk keeper calls cost the caller 0 QU
  - at real table sizes, the 600-node scale run (v3) overwrote 2 live checks and 6 live samples, evicted 0 live votes, and skipped 0 checks and 0 samples

### Step 15. Audit: every QU accounted for

_6/6 checks, 0.0s_

- ✅ QU conserved: minted = balances + burned
- ✅ no account below zero
- ✅ contract balance = what it owes, minus only the BEGIN_EPOCH re-check fees — shortfall 70,000 QU
- ✅ net changes sum to zero (nothing created, nothing lost)
- ✅ every open sample is resolved or still inside its window
- ✅ only F4's stalled check is left undecided — 1 stalled

  -     model proposer: -2,000,280,000 QU
  -          operators: -1,800,110,000 QU
  -   users and others: -5,166,083 QU
  -             miners: -1,999,592 QU
  -     model creators: +1,150 QU
  -       shareholders: +1,352 QU
  -             burned: +2,522,962 QU
  -              nodes: +100,166,167 QU
  -    contract (held): +3,704,864,044 QU
  - 15,731 user/node/keeper transactions, 15,264 computor attestations
  - burned 2,522,962 QU in total, of which 201,150 from slashed bonds and 360,000 oracle fees

**Where the money went (net change per group, QU)**

| Group | Net |
|---|---|
| model proposer | -2,000,280,000 |
| operators | -1,800,110,000 |
| users and others | -5,166,083 |
| miners | -1,999,592 |
| model creators | +1,150 |
| shareholders | +1,352 |
| burned | +2,522,962 |
| nodes | +100,166,167 |
| contract (held) | +3,704,864,044 |

**Transactions by procedure**

| Procedure | Count |
|---|---|
| AttestCheck | 10,235 |
| AttestEvolution | 3,013 |
| CommitHiddenTests | 1,011 |
| AttestChampion | 1,005 |
| RevealReceipt | 103 |
| PeerCheck | 95 |
| SettleBatch | 79 |
| OpenSession | 43 |
| SetHosting | 35 |
| RegisterNode | 16 |
| RequestInference | 15 |
| SubmitAnswer | 14 |
| SetCapacity | 12 |
| FinalizeSession | 12 |
| CloseSession | 11 |
| SubmitLineage | 8 |
| RegisterOperator | 7 |
| ProposeModel | 6 |
| ExitNode | 4 |
| RevealHiddenTests | 4 |
| ExpireRequest | 2 |
| ExpireSample | 1 |
| computor attestations | 15,264 |

## What this does and doesn't show

- The contract mirror follows QGraft.h procedure by procedure, but it is Python, not the compiled contract. K12 and signatures are stand-ins (SHA3-256, Ed25519 or a fast keyed hash).
- Timing at scale comes from the node profile, not from real machines; step 11 measures a real model when one is configured, and step 13 measures the real HTTP path on this machine.
- Oracles are local stubs with the proposed fee and callback shape.
- Money is exact: every step checks that QU is conserved and that the contract holds what it owes.

# QGraft simulation report

Run 2026-12-14 10:19 UTC. Contract: **QGraft.h v7** (v6 + table-exhaustion fixes). Backend for the 2B stand-in: `fake`.

**27/27 checks passed. 0 findings.**

## Steps

### Step 09. Evolution: hidden tests, miners, champion, graft, royalties

_27/27 checks, 8.1s_

- ✅ vote opens lineage 0 on the ternary model
- ✅ 451 computors agree on the hidden-test commitment
- ✅ a wrong secret can't open the hidden tests
- ✅ hidden tests revealed after submissions closed
- ✅ no submissions once the tests are public
- ✅ champion re-scored on this epoch's hidden tests — champion 54.9%
- ✅ cheater's claim didn't reproduce: rejected, deposit burned
- ✅ best verified challenger grafted onto the lineage — miner-1: +4 seeds, hidden 54.9% -> 55.0%
- ✅ new champion score recorded
- ✅ honest miners get their deposits back (75% if they didn't beat the champion, v7)
- ✅ cheater's deposit stays burned
- ✅ 451 computors agree on the hidden-test commitment
- ✅ a wrong secret can't open the hidden tests
- ✅ hidden tests revealed after submissions closed
- ✅ no submissions once the tests are public
- ✅ champion re-scored on this epoch's hidden tests — champion 58.1%
- ✅ cheater's claim didn't reproduce: rejected, deposit burned
- ✅ no challenger beat the champion on hidden tests: nothing grafted
- ✅ honest miners get their deposits back (75% if they didn't beat the champion, v7)
- ✅ cheater's deposit stays burned
- ✅ evolution produced a graft within the epochs run — 2 epoch(s) max
- ✅ answers from the evolved organism pass peer checks (everyone rebuilds the same weights) — {'revealed': 14, 'peer_agreed': 14}
- ✅ 10% of lineage fees go to the royalty pool — 408 QU
- ✅ royalties paid to the seed author at epoch end — miner-1 earned 408 QU
- ✅ QU conserved: minted = balances + burned
- ✅ no account below zero
- ✅ contract holds exactly what it owes

  - generator qpi-divmod-v1: expected answers from QPI's div and mod, compiled and run (cached table) from qgsim/engine/qpi/
  - epoch 5: mining round 1
  -   miner-0: 2 seeds, claims practice score 81.87%
  -   miner-1: 4 seeds, claims practice score 81.93%
  -   miner-cheat: 5 seeds, claims practice score 99.99%
  -   miner-0: hidden 54.9%, guard ok, claim reproduced
  -   miner-1: hidden 55.0%, guard ok, claim reproduced
  -   miner-cheat: hidden 54.8%, guard ok, claim did NOT reproduce
  - lineage now 4 seeds (32 bytes) changing 8 of 102,400 weights
  - epoch 6: mining round 2
  -   miner-0: 4 seeds, claims practice score 82.02%
  -   miner-1: 4 seeds, claims practice score 82.16%
  -   miner-cheat: 5 seeds, claims practice score 99.99%
  -   miner-0: hidden 58.1%, guard ok, claim reproduced
  -   miner-1: hidden 58.0%, guard ok, claim reproduced
  -   miner-cheat: hidden 58.1%, guard ok, claim did NOT reproduce

## What this does and doesn't show

- The contract mirror follows QGraft.h procedure by procedure, but it is Python, not the compiled contract. K12 and signatures are stand-ins (SHA3-256, Ed25519 or a fast keyed hash).
- Timing at scale comes from the node profile, not from real machines; step 11 measures a real model when one is configured, and step 13 measures the real HTTP path on this machine.
- Oracles are local stubs with the proposed fee and callback shape.
- Money is exact: every step checks that QU is conserved and that the contract holds what it owes.

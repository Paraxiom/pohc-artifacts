#!/usr/bin/env python3
"""
PoHC coherence-witness simulation -- CHSH on the entanglement field (2026-08-12).

What this simulation shows (SIMULATED physics; it validates the estimator and
threshold logic, not any device):
  * a sampled ideal entangled model approaches S -> 2*sqrt(2) ~ 2.828  -> witness accepts
  * a sampled OPTIMAL local-hidden-variable strategy stays at S <= 2   -> witness rejects

This is the numerical companion to the machine-checked Lean theorem
  QHProofs/CHSH.lean :: chsh_classical   ( |E[CHSH]| <= 2 for every local hidden-variable model ),
which proves no LOCAL classical strategy exceeds 2 in expectation. Here we sample both sides.
Scope caveat (same as the paper's): the bound constrains a co-located or node-controlled
rig only when the CHSH assumptions are externally enforced (settings independent of the
devices, no cross-wing communication, no post-selection) -- the device-independent tier.

Physical intuition (not a proof): room-temperature silicon decoheres in ~femtoseconds and
holds no entanglement, so any strategy it implements is local-classical and, under enforced
CHSH assumptions, Tsirelson-blind: bounded by S <= 2 in expectation.

Honest scope: this demonstrates the PRINCIPLE under an ideal Bell model. It does NOT prove
physical realization (loophole-free entanglement over distance) or composition into an
N-validator witness -- those remain the open frontier (QNT-Lattice / Tupkary-Barbeau).

Reproducible, seed-pinned (a "recorded run").  Run: python3 pohc-chsh-witness-sim-2026-08-12.py
"""

import math, random

SEED = 20260812
random.seed(SEED)

# ---- CHSH standard measurement settings (radians); the angle set maximizing the quantum value
a0, a1 = 0.0, math.pi / 4            # Alice: 0 deg, 45 deg
b0, b1 = math.pi / 8, 3 * math.pi / 8  # Bob: 22.5 deg, 67.5 deg
SETTINGS = [(a0, b0), (a0, b1), (a1, b0), (a1, b1)]
SIGNS    = [+1, -1, +1, +1]          # S = E(a0,b0) - E(a0,b1) + E(a1,b0) + E(a1,b1)
N = 400_000                          # samples per correlation term

# ---------- 1. QUANTUM arm: sampled ideal Phi+ Bell-state model ----------
# Joint probs at analyzer angles a,b:  P(agree)=cos^2(a-b), P(disagree)=sin^2(a-b)
#   => E(a,b) = <AB> = cos(2(a-b))       (Tsirelson-saturating with the settings above)
def sample_quantum_E(a, b, n):
    p_agree = math.cos(a - b) ** 2
    acc = 0
    for _ in range(n):
        acc += 1 if random.random() < p_agree else -1
    return acc / n

# ---------- 2. CLASSICAL arm: optimal local-hidden-variable strategy ----------
# Shared classical randomness lambda; deterministic local outputs A(x,lambda), B(y,lambda).
# This is the strongest strategy INSIDE the LHV class the theorem covers; chsh_classical
# bounds its expectation at 2, and the optimal one approaches 2. (A co-located rig that
# sees both settings is OUTSIDE this class and is not bounded here.)
def A_out(x, lam):
    return 1 if math.cos(2 * (x - lam)) >= 0 else -1
def B_out(y, lam):
    return 1 if math.cos(2 * (y - lam)) >= 0 else -1
def sample_classical_E(a, b, n):
    acc = 0
    for _ in range(n):
        lam = random.uniform(0, math.pi)   # shared hidden variable per trial
        acc += A_out(a, lam) * B_out(b, lam)
    return acc / n

def chsh(sampler):
    terms = [sampler(a, b, N) for (a, b) in SETTINGS]
    return sum(s * t for s, t in zip(SIGNS, terms)), terms

THRESH, MARGIN = 2.0, 0.03  # finite-sample guard band above the classical ceiling

print(f"PoHC coherence-witness simulation   seed={SEED}   N={N:,} samples/term")
print(f"classical ceiling (any LOCAL strategy, in expectation):  S <= 2      [machine-proven: QHProofs/CHSH.lean]")
print(f"Tsirelson quantum bound:                  S <= 2v2 = {2*math.sqrt(2):.4f}")
print("-" * 72)

Sq, tq = chsh(sample_quantum_E)
Sc, tc = chsh(sample_classical_E)
print(f"QUANTUM arm (sampled ideal model):    S = {Sq:.4f}   E={[round(x,3) for x in tq]}")
print(f"CLASSICAL arm (optimal sampled LHV):       S = {Sc:.4f}   E={[round(x,3) for x in tc]}")
print("-" * 72)

def verdict(S):
    return ("PASS   -> witness accepts (sampled quantum model above the LHV ceiling)"
            if S > THRESH + MARGIN else
            "REJECT -> at or below the classical ceiling")
print(f"witness( quantum arm )  : {verdict(Sq)}")
print(f"witness( classical arm ): {verdict(Sc)}")
print("-" * 72)
ok = (Sq > THRESH + MARGIN) and (Sc <= THRESH + MARGIN)
print("RESULT:",
      "SIMULATION CONSISTENT WITH THEORY -- the sampled quantum model exceeds the LHV\n"
      "        ceiling (machine-checked: chsh_classical); the sampled optimal LHV strategy\n"
      "        does not. Simulated physics: validates the estimator and threshold logic,\n"
      "        not any device. The bound binds co-located hardware only under externally\n"
      "        enforced CHSH assumptions (the device-independent tier)."
      if ok else "UNEXPECTED -- inspect settings/seed.")

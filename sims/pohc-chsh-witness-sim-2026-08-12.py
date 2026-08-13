#!/usr/bin/env python3
"""
PoHC coherence-witness simulation -- CHSH on the entanglement field (2026-08-12).

LOAD-BEARING claim, demonstrated executably:
  * a genuine quantum (entangled) link violates CHSH:  S -> 2*sqrt(2) ~ 2.828  -> witness PASSES
  * the BEST classical / local / co-located faker ("$50 attenuator") is capped: S <= 2 -> witness REJECTS

This is the numerical companion to the machine-checked Lean theorem
  QHProofs/CHSH.lean :: chsh_classical   ( |E[CHSH]| <= 2 for every local hidden-variable model ),
which PROVES no classical strategy can exceed 2. Here we watch the quantum side cross that
ceiling by sampling, and the strongest classical faker fail to.

WHY no classical hardware can forge it: room-temperature silicon (~1e9 electrons/gate, strong
300 K thermal coupling) decoheres in ~femtoseconds. It cannot hold the coherent phase /
entanglement needed to exceed S=2. Analog != quantum: a continuum of noisy classical voltages
is still a definite LOCAL state, so it lives under the S<=2 ceiling.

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

# ---------- 1. QUANTUM source: Phi+ Bell state (photon polarization) ----------
# Joint probs at analyzer angles a,b:  P(agree)=cos^2(a-b), P(disagree)=sin^2(a-b)
#   => E(a,b) = <AB> = cos(2(a-b))       (Tsirelson-saturating with the settings above)
def sample_quantum_E(a, b, n):
    p_agree = math.cos(a - b) ** 2
    acc = 0
    for _ in range(n):
        acc += 1 if random.random() < p_agree else -1
    return acc / n

# ---------- 2. CLASSICAL faker: strongest local-hidden-variable / co-located strategy ----------
# Shared classical randomness lambda (the "attenuator seed") known to BOTH co-located parties.
# Deterministic local outputs A(x,lambda), B(y,lambda) -- the most a classical adversary can do.
# Bell/CHSH (and chsh_classical.lean) guarantee this can never exceed S=2; the optimal one hits 2.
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
print(f"classical ceiling (ANY local strategy):  S <= 2      [machine-proven: QHProofs/CHSH.lean]")
print(f"Tsirelson quantum bound:                  S <= 2v2 = {2*math.sqrt(2):.4f}")
print("-" * 72)

Sq, tq = chsh(sample_quantum_E)
Sc, tc = chsh(sample_classical_E)
print(f"QUANTUM link (genuine entanglement):  S = {Sq:.4f}   E={[round(x,3) for x in tq]}")
print(f"CLASSICAL faker ($50 attenuator):     S = {Sc:.4f}   E={[round(x,3) for x in tc]}")
print("-" * 72)

def verdict(S):
    return ("PASS   -> witness accepts (genuine quantum correlation)"
            if S > THRESH + MARGIN else
            "REJECT -> capped at the classical ceiling; faker caught")
print(f"witness( quantum link ) : {verdict(Sq)}")
print(f"witness( classical fake) : {verdict(Sc)}")
print("-" * 72)
ok = (Sq > THRESH + MARGIN) and (Sc <= THRESH + MARGIN)
print("RESULT:",
      "LOAD-BEARING CLAIM DEMONSTRATED -- the quantum link crosses the ceiling that,\n"
      "        by chsh_classical, no classical/co-located hardware can reach."
      if ok else "UNEXPECTED -- inspect settings/seed.")

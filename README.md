# PoHC paper artifacts

Companion artifacts for *"Anchoring Consensus in Quantum Key Distribution: Anchoring Consensus in Quantum Key Distribution Without Overclaiming: a
Retraction, a Model-Level Finality Lemma, and a Labeled Integration"* (S. Cormier, Paraxiom Technologies, 2026).

Extracted from the QuantumHarmony workspace at commit `10d5fd9` (source
repository private; these artifacts are the independently checkable claims).

## What is here

### `lean/` — the paper's entire Lean inventory, deliberately minimal
Three modules, and only three, because the paper claims exactly this in Lean:

- **`QHProofs/FinalityModel.lean`** — the certificate-level finality-safety
  theorem for the exact deployed rule: validators, a vote relation, a Byzantine
  set with 3f < N, honest single-voting, and certificates of size ≥ ⌈2N/3⌉
  (computed as (2N+2)/3 in ℕ). `finality_unique`: two certificates at one
  height name the same block. `n3_forces_f0`: at N = 3 the hypothesis forces
  f = 0 — the deployed 2-of-3 rule tolerates no Byzantine validator; tolerance
  begins at N = 4. Model-level; no refinement to the implementation; safety only.
- **`QHProofs/Consensus.lean`** — six short integer counting lemmas for the
  quorum arithmetic in *strict* (q·3 > n·2) form. No validators, votes, blocks,
  or heights appear in this file; it is arithmetic, and its header says so.
- **`QHProofs/CHSH.lean`** — `chsh_classical`: any finite local-hidden-variable
  model (deterministic ±1 responses, convex weights) satisfies |E[CHSH]| ≤ 2.
  The elementary bound the on-chain gate slashes against — the floor, not the
  height (cf. Zhao & Yu, "Formalizing CHSH Rigidity in Lean 4", arXiv:2604.03884).

Verify:

```bash
cd lean
lake exe cache get   # fetch the Mathlib build cache (pinned v4.27.0)
lake build
grep -rn "sorry" QHProofs/   # hits, if any, are in comments only
```

Zero `sorry`. No axioms beyond Lean's standard base (`propext`,
`Classical.choice`, `Quot.sound`) inherited through Mathlib.

### `evidence/` — recorded-run evidence packs
Every pack labels each component **REAL / MOCK / SIMULATED**; the labels are the
methodology. Verdicts of the on-chain gate runs are storage *deltas* read at the
finalized head, never log lines.

| Pack | What it records |
|---|---|
| `pohc-e1-evidence-2026-08-12.json` | fully simulated E1 pipeline (mock chain) |
| `pohc-e1-real-evidence-2026-08-12.json` | real Falcon-512 attestation, real devnet, inclusion + finality + storage-row proof |
| `pohc-e1-gate-evidence-2026-08-12.json` | honest claim → gate **ADMITTED** (stake +256) |
| `pohc-e1-slash-evidence-2026-08-13.json` | forged claim (valid signature, sub-threshold witness) → gate **SLASHED** (slashes +1, stake +0) |

### `sims/` — simulation and run scripts
- `pohc-chsh-witness-sim-*.py` and `pohc-e1-recorded-run-*.py` are **standalone**:
  `python3 <script>`, seed-pinned, stdlib only. Finite-sample note: CHSH estimates
  carry a standard error of ≈0.006 at 50,000 samples per correlator, so individual
  estimates may fluctuate above 2√2; the expectation cannot.
- `pohc-e1-real-run-*.py` and `pohc-e1-gate-run-*.py` are **reference**: they
  require the chain workspace and a running devnet (paths marked
  `<CHAIN-WORKSPACE>` / `<DEVNET-WORKDIR>`, all overridable via `GATE_*`
  environment variables). Included for methodology transparency.

### `diagrams/` — figure sources
Graphviz sources and renders for the paper's figures (trust spectrum, the v1
failure, L2 grounding, architecture, provenance gap, recorded-run pipeline,
witness-as-sidecar, and a plain-words overview).

## What these artifacts do NOT establish

Integration is feasibility, never security. Nothing here proves the coherence
witness sound: the gate enforces consistency rules on signed claims; physical
enforcement (device-independent Bell tests) is the stated open frontier. The
KMS in every recorded run is mock, and the witness physics is simulated. The
paper's proof-status map (proven / design / feasibility / open) is the
authoritative statement of scope.

## License

MIT. Verification material is most useful unencumbered.

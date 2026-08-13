/-
  QHProofs.CHSH

  Classical CHSH (Bell) bound — the formal root of the procedural-fairness /
  entanglement-certified stake in Proof of Coherence v2/v3.

  Key results:
    - chsh_pointwise      — for ±1 outcomes, the CHSH value lies in [-2, 2]
    - chsh_abs_pointwise  — |CHSH value| ≤ 2 (pointwise)
    - chsh_classical      — |E[CHSH]| ≤ 2 for ANY local probability distribution
                            (the classical / local-hidden-variable bound)

  Significance: a violation S > 2 is therefore impossible for any classical
  (local) strategy; quantum mechanics allows S ≤ 2√2 (Tsirelson — a harder
  follow-on, left as future work, NOT a `sorry`). PoC v3 uses S ≥ S_min as the
  unforgeable, Tsirelson-capped, proximity-flat stake primitive.

  Mirrors: docs/proof-of-coherence-v2/ (the Proof of Coherence v2 paper).
  Tier 3 verification (Lean 4). Zero sorries.

  NOTE: written to compile against Mathlib (Lean 4.27.0); verify with `lake build`.
-/

import Mathlib

namespace QHProofs.CHSH

/-- The CHSH correlator value for a single deterministic assignment of the four
    ±1 observables `a, a', b, b'`. -/
def chsh (a a' b b' : ℝ) : ℝ := a * b - a * b' + a' * b + a' * b'

/-- **Pointwise CHSH bound.** For any assignment of `±1` values to the four
    observables, the CHSH value lies in the interval `[-2, 2]`.

    Proof: `a(b - b') + a'(b + b')`; for `b, b' ∈ {-1, 1}` exactly one of
    `(b - b')` and `(b + b')` is `0` and the other is `±2`, so the whole
    expression is `±2`. Verified here by exhaustion over the 16 cases. -/
theorem chsh_pointwise (a a' b b' : ℝ)
    (ha : a = 1 ∨ a = -1) (ha' : a' = 1 ∨ a' = -1)
    (hb : b = 1 ∨ b = -1) (hb' : b' = 1 ∨ b' = -1) :
    chsh a a' b b' ≤ 2 ∧ -2 ≤ chsh a a' b b' := by
  unfold chsh
  rcases ha with rfl | rfl <;> rcases ha' with rfl | rfl <;>
    rcases hb with rfl | rfl <;> rcases hb' with rfl | rfl <;>
    constructor <;> norm_num

/-- `|CHSH value| ≤ 2` for any `±1` assignment. -/
theorem chsh_abs_pointwise (a a' b b' : ℝ)
    (ha : a = 1 ∨ a = -1) (ha' : a' = 1 ∨ a' = -1)
    (hb : b = 1 ∨ b = -1) (hb' : b' = 1 ∨ b' = -1) :
    |chsh a a' b b'| ≤ 2 := by
  have h := chsh_pointwise a a' b b' ha ha' hb hb'
  rw [abs_le]
  exact ⟨h.2, h.1⟩

/-- **Classical (local hidden variable) CHSH bound.** For any finite probability
    distribution `p` over hidden states `ι`, and any `±1`-valued local response
    functions `A, A', B, B'`, the expected CHSH value satisfies `|E[CHSH]| ≤ 2`.

    This is the bound a classical strategy cannot beat; a measured `S > 2`
    certifies genuine (non-local) quantum correlations. -/
theorem chsh_classical {ι : Type*} [Fintype ι]
    (p A A' B B' : ι → ℝ)
    (hp0 : ∀ i, 0 ≤ p i) (hp1 : ∑ i, p i = 1)
    (hA  : ∀ i, A i = 1 ∨ A i = -1) (hA' : ∀ i, A' i = 1 ∨ A' i = -1)
    (hB  : ∀ i, B i = 1 ∨ B i = -1) (hB' : ∀ i, B' i = 1 ∨ B' i = -1) :
    |∑ i, p i * chsh (A i) (A' i) (B i) (B' i)| ≤ 2 := by
  have hbound : ∀ i, |chsh (A i) (A' i) (B i) (B' i)| ≤ 2 :=
    fun i => chsh_abs_pointwise (A i) (A' i) (B i) (B' i) (hA i) (hA' i) (hB i) (hB' i)
  rw [abs_le]
  refine ⟨?_, ?_⟩
  · -- lower bound: -2 ≤ ∑ p i * chsh_i
    have hstep : ∀ i ∈ Finset.univ, p i * (-2) ≤ p i * chsh (A i) (A' i) (B i) (B' i) := by
      intro i _
      exact mul_le_mul_of_nonneg_left (abs_le.mp (hbound i)).1 (hp0 i)
    calc (-2 : ℝ) = (∑ i, p i) * (-2) := by rw [hp1]; ring
      _ = ∑ i, p i * (-2) := by rw [Finset.sum_mul]
      _ ≤ ∑ i, p i * chsh (A i) (A' i) (B i) (B' i) := Finset.sum_le_sum hstep
  · -- upper bound: ∑ p i * chsh_i ≤ 2
    have hstep : ∀ i ∈ Finset.univ, p i * chsh (A i) (A' i) (B i) (B' i) ≤ p i * 2 := by
      intro i _
      exact mul_le_mul_of_nonneg_left (abs_le.mp (hbound i)).2 (hp0 i)
    calc ∑ i, p i * chsh (A i) (A' i) (B i) (B' i)
          ≤ ∑ i, p i * 2 := Finset.sum_le_sum hstep
      _ = (∑ i, p i) * 2 := by rw [Finset.sum_mul]
      _ = 2 := by rw [hp1]; ring

end QHProofs.CHSH

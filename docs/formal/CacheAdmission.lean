import Std
namespace CacheAdmission

def CollidesAt {K : Type} (key : Nat → K) (j : Nat) : Prop :=
  ∃ i, i < j ∧ key i = key j

-- Local first repeated digit bounds a possible repeat in the product.
-- The digit model supplies order separation and a rank lower bound.
theorem collision_lower_bound {K : Type}
    (digit : Nat → Nat → Nat) (project : Nat → Nat → K)
    (stride first : Nat → Nat) (key : Nat → Nat → K)
    (readKey : ∀ r d, key r d = project d (digit r d))
    (separate : ∀ i j, i < j → ∃ d, digit i d < digit j d)
    (rankBound : ∀ r d, digit r d * stride d ≤ r)
    (localBound : ∀ d i j, i < j → project d i = project d j → first d ≤ j)
    (i j : Nat) (lt : i < j) (eq : key i = key j) :
    ∃ d, first d * stride d ≤ j := by
  obtain ⟨d,hd⟩ := separate i j lt
  have he : project d (digit i d) = project d (digit j d) := by
    rw [← readKey i d, ← readKey j d, eq]
  exact ⟨d, Nat.le_trans (Nat.mul_le_mul_right _ (localBound d _ _ hd he)) (rankBound j d)⟩

theorem prefix_no_collision {K : Type}
    (digit : Nat → Nat → Nat) (project : Nat → Nat → K)
    (stride first : Nat → Nat) (key : Nat → Nat → K)
    (readKey : ∀ r d, key r d = project d (digit r d))
    (separate : ∀ i j, i < j → ∃ d, digit i d < digit j d)
    (rankBound : ∀ r d, digit r d * stride d ≤ r)
    (localBound : ∀ d i j, i < j → project d i = project d j → first d ≤ j)
    (n : Nat) (bound : ∀ d, n ≤ first d * stride d) :
    ∀ j, j < n → ¬ CollidesAt key j := by
  intro j hj ⟨i,hi,he⟩
  obtain ⟨d,hd⟩ := collision_lower_bound digit project stride first key readKey
    separate rankBound localBound i j hi he
  have hb := bound d
  exact (Nat.not_lt_of_ge (Nat.le_trans hb hd)) hj

-- Adding a budget to a key cannot introduce a collision.
theorem refined_key_collision {K B : Type} (key : Nat → K)
    (budget : Nat → B) (j : Nat) :
    CollidesAt (fun i => (key i, budget i)) j → CollidesAt key j := by
  rintro ⟨i, hi, he⟩
  exact ⟨i, hi, congrArg Prod.fst he⟩

-- A witness varying one coordinate gives a collision at its weighted rank.
-- These hypotheses are satisfied by the all-zero other digits in a
-- nonempty Cartesian product; the concrete arithmetic is checked separately.
theorem embedded_repeat {K : Type} (key : Nat → Nat → K)
    (project : Nat → Nat → K) (stride : Nat → Nat)
    (atDigit : ∀ d i, key (i * stride d) d = project d i)
    (other : ∀ d e i j, e ≠ d → key (i * stride d) e = key (j * stride d) e)
    (d i j : Nat) (hstride : 0 < stride d) (hlt : i < j)
    (hrep : project d i = project d j) :
    CollidesAt key (j * stride d) := by
  refine ⟨i * stride d, Nat.mul_lt_mul_of_pos_right hlt hstride, ?_⟩
  funext e
  by_cases h : e = d
  · subst e
    rw [atDigit, atDigit, hrep]
  · exact other d e i j h

#print axioms collision_lower_bound
#print axioms prefix_no_collision
#print axioms refined_key_collision
#print axioms embedded_repeat
end CacheAdmission

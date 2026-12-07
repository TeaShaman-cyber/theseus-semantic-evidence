import Std
namespace PrefixReplay
-- State includes the complete evidence prefix and the continuation cursor.
-- The finite list models already selected observations, not CFG feasibility.
def replay {S O : Type} (step : S → O → S) (s : S) (xs : List O) : S :=
  xs.foldl step s

theorem resume {S O : Type} (step : S → O → S) (s : S)
    (pre suffix : List O) :
    replay step s (pre ++ suffix) = replay step (replay step s pre) suffix := by
  simp [replay, List.foldl_append]

theorem resume_equal {S O : Type} (step : S → O → S)
    (a b : S) (suffix : List O) (h : a = b) :
    replay step a suffix = replay step b suffix := by rw [h]

theorem local_key_step {S I K : Type} (step : S → I → S) (key : S → I → K)
    (sound : ∀ s a b, key s a = key s b → step s a = step s b)
    (s : S) (a b : I) (h : key s a = key s b) :
    step s a = step s b := sound s a b h

-- Cached transition is only interchangeable under the same state and
-- the same admitted observations. Budgets may be included in the state.
theorem reuse_suffix {S I K : Type} (step : S → I → S) (key : S → I → K)
    (sound : ∀ s a b, key s a = key s b → step s a = step s b)
    (s : S) (a b : I) (h : key s a = key s b) (suffix : List I) :
    replay step (step s a) suffix = replay step (step s b) suffix := by
  rw [sound s a b h]

-- Same location alone is not sufficient when the memory differs.
theorem location_not_enough :
    ((0, 1) : Nat × Nat).1 = ((0, 2) : Nat × Nat).1 ∧
    ((0, 1) : Nat × Nat).2 ≠ ((0, 2) : Nat × Nat).2 := by decide

#print axioms resume
#print axioms resume_equal
#print axioms local_key_step
#print axioms reuse_suffix
#print axioms location_not_enough
end PrefixReplay

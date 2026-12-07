import Std
namespace PrefixLiveness

-- Nonnegative mixed-radix weights; a finite coordinatewise bound bounds rank.
def rank : List (Nat × Nat) → Nat
  | [] => 0
  | (x,w) :: xs => x*w + rank xs

inductive Bounded : List (Nat × Nat) → List (Nat × Nat) → Prop where
  | nil : Bounded [] []
  | cons {x y : Nat × Nat} {xs ys} :
      x.1 ≤ y.1 ∧ x.2 = y.2 → Bounded xs ys → Bounded (x :: xs) (y :: ys)

theorem rank_mono (a b : List (Nat × Nat))
    (h : Bounded a b) :
    rank a ≤ rank b := by
  induction h with
  | nil => exact Nat.le_refl 0
  | cons h ht ih =>
    simp only [rank]
    exact Nat.add_le_add (by rw [h.2]; exact Nat.mul_le_mul_right _ h.1) ih

theorem expired_no_hit (a b : List (Nat × Nat)) (now : Nat)
    (compatible : Bounded a b)
    (expired : rank b < now) :
    rank a < now := Nat.lt_of_le_of_lt (rank_mono a b compatible) expired

theorem refinement_bound (x a b : Nat) (ha : x ≤ a) (hb : x ≤ b) :
    x ≤ min a b := Nat.le_min.mpr ⟨ha,hb⟩

theorem refined_expiry (a b : Nat) : min a b ≤ a := Nat.min_le_left a b

#print axioms rank_mono
#print axioms expired_no_hit
#print axioms refinement_bound
#print axioms refined_expiry
end PrefixLiveness

import Std
namespace AddressGeometry

def capacity (bits unitBytes : Nat) : Nat := 2^bits * unitBytes
def valid (bits unitBytes raw width : Nat) : Prop :=
  0 < unitBytes ∧ raw < 2^bits ∧ 0 < width ∧
  raw * unitBytes + width ≤ capacity bits unitBytes

theorem footprint_in_bounds {b u a w : Nat} (h : valid b u a w)
    (i : Nat) (hi : i < w) : a*u+i < capacity b u := by
  have hb := h.2.2.2
  omega

theorem width_one_word_fits {b u a : Nat} (hu : 0 < u) (ha : a < 2^b) :
    valid b u a u := by
  refine ⟨hu, ha, hu, ?_⟩
  unfold capacity
  have h := Nat.mul_le_mul_right u (show a+1 ≤ 2^b by omega)
  rw [Nat.add_mul, Nat.one_mul] at h
  exact h

theorem final_word_exact {b u : Nat} (hu : 0 < u) :
    valid b u (2^b-1) u := by
  apply width_one_word_fits hu
  have hp : 0 < 2^b := Nat.pow_pos (by decide)
  omega

theorem final_word_crosses {b u w : Nat} (hw : u < w) :
    ¬ valid b u (2^b-1) w := by
  intro h
  have hp : 0 < 2^b := Nat.pow_pos (by decide)
  have he : 2^b-1+1 = 2^b := by omega
  have hm := congrArg (fun x : Nat => x*u) he
  change (2^b-1+1)*u = 2^b*u at hm
  rw [Nat.add_mul, Nat.one_mul] at hm
  have hb := h.2.2.2
  unfold capacity at hb
  omega

theorem raw_check_counterexample :
    65535 + 4 ≤ capacity 16 2 ∧ ¬ valid 16 2 65535 4 := by
  unfold valid capacity
  decide

theorem byte_unit_equivalence {b a w : Nat} :
    valid b 1 a w ↔ 0 < w ∧ a+w ≤ 2^b := by
  unfold valid capacity
  simp
  omega

theorem distinct_word_starts {a c u : Nat} (hu : 0 < u) (h : a < c) :
    a*u < c*u := by
  exact Nat.mul_lt_mul_of_pos_right h hu

theorem width_monotonic {b u a w v : Nat} (h : valid b u a w)
    (hv : 0 < v) (hle : v ≤ w) : valid b u a v := by
  exact ⟨h.1,h.2.1,hv,by have hb := h.2.2.2; omega⟩

#print axioms footprint_in_bounds
#print axioms width_one_word_fits
#print axioms final_word_exact
#print axioms final_word_crosses
#print axioms raw_check_counterexample
#print axioms byte_unit_equivalence
#print axioms distinct_word_starts
#print axioms width_monotonic
end AddressGeometry

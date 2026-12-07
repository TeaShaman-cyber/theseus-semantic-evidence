import Std
namespace PhiSnapshot
abbrev Env := Nat → Option Nat
abbrev Sources := Nat → Option Nat

def phi (old : Env) (src : Sources) : Env :=
  fun d => match src d with
  | none => old d
  | some s => old s

def put (env : Env) (d : Nat) (v : Option Nat) : Env :=
  fun k => if k = d then v else env k

def swapSources : Sources := fun k =>
  if k = 0 then some 1 else if k = 1 then some 0 else none

theorem phi_selected (old : Env) (src : Sources) (d s : Nat)
    (h : src d = some s) : phi old src d = old s := by
  simp [phi, h]

theorem phi_outside (old : Env) (src : Sources) (d : Nat)
    (h : src d = none) : phi old src d = old d := by
  simp [phi, h]

theorem swap_exact (old : Env) :
    phi old swapSources 0 = old 1 ∧ phi old swapSources 1 = old 0 := by
  simp [phi, swapSources]

theorem swap_involution (old : Env) :
    phi (phi old swapSources) swapSources = old := by
  funext k
  by_cases h0 : k = 0
  · subst k
    simp [phi, swapSources]
  · by_cases h1 : k = 1
    · subst k
      simp [phi, swapSources]
    · simp [phi, swapSources, h0, h1]

theorem sequential_not_swap (old : Env) (h : old 0 ≠ old 1) :
    put (put old 0 (old 1)) 1 (put old 0 (old 1) 0) ≠ phi old swapSources := by
  intro he
  have ht := congrFun he 1
  simp [put, phi, swapSources] at ht
  exact h ht.symm

-- Budget is checked before any member of the group is committed.
def enterPhi (old : Env) (src : Sources) (cost remaining : Nat) :
    Env × Nat :=
  if cost ≤ remaining then (phi old src, remaining-cost) else (old, remaining)

theorem insufficient_budget (old : Env) (src : Sources) (cost remaining : Nat)
    (h : remaining < cost) : enterPhi old src cost remaining = (old,remaining) := by
  simp [enterPhi, Nat.not_le.mpr h]

theorem sufficient_budget (old : Env) (src : Sources) (cost remaining : Nat)
    (h : cost ≤ remaining) : enterPhi old src cost remaining =
      (phi old src, remaining-cost) := by simp [enterPhi, h]

-- Edge selection must precede evaluation; the two alternatives may differ.
def edgePhi (old : Env) (sources : Nat → Sources) (slot : Nat) : Env :=
  phi old (sources slot)

theorem selected_edge (old : Env) (sources : Nat → Sources) (slot d s : Nat)
    (h : sources slot d = some s) : edgePhi old sources slot d = old s := by
  exact phi_selected old (sources slot) d s h

#print axioms phi_selected
#print axioms phi_outside
#print axioms swap_exact
#print axioms swap_involution
#print axioms sequential_not_swap
#print axioms insufficient_budget
#print axioms sufficient_budget
#print axioms selected_edge
end PhiSnapshot

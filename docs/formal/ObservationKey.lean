import Std
namespace ObservationKey
abbrev Seed := Nat → Option Nat
inductive Kind where
  | exact
  | guard
  deriving DecidableEq
abbrev Request := Kind × Nat

def guardObs (x : Option Nat) : Option Nat :=
  match x with
  | none => none
  | some n => if n < 256 then some (if n = 0 then 0 else 1) else none

def observe (seed : Seed) (r : Request) : Option Nat :=
  match r.1 with
  | .exact => seed r.2
  | .guard => guardObs (seed r.2)

theorem positive_byte (x : Nat) (h0 : 0 < x) (h8 : x < 256) :
    guardObs (some x) = some 1 := by
  simp [guardObs, h8, Nat.ne_of_gt h0]

theorem overwide (x : Nat) (h : 256 ≤ x) :
    guardObs (some x) = none := by
  simp [guardObs, Nat.not_lt.mpr h]

theorem zero_class : guardObs (some 0) = some 0 := by decide

theorem unknown_class : guardObs none = none := rfl

-- All mutable state, memory, trace and counters belong to S.
-- The request function can depend on that complete state.
def run {S : Type} (request : S → Option Request)
    (advance : S → Option Nat → S) (seed : Seed) : Nat → S → S
  | 0, s => s
  | n+1, s => match request s with
    | none => s
    | some r => run request advance seed n (advance s (observe seed r))

theorem replay_congr {S : Type} (request : S → Option Request)
    (advance : S → Option Nat → S) (allowed : Request → Prop)
    (a b : Seed)
    (admission : ∀ s r, request s = some r → allowed r)
    (agree : ∀ r, allowed r → observe a r = observe b r) (n : Nat) (s : S) :
    run request advance a n s = run request advance b n s := by
  induction n generalizing s with
  | zero => rfl
  | succ n ih =>
    cases h : request s with
    | none => simp [run, h]
    | some r =>
      simp only [run, h]
      rw [agree r (admission s r h)]
      exact ih _

-- Key must determine all observations the machine may request.
theorem factors_through_key {S K : Type} (request : S → Option Request)
    (advance : S → Option Nat → S) (allowed : Request → Prop)
    (key : Seed → K)
    (admission : ∀ s r, request s = some r → allowed r)
    (key_sound : ∀ a b, key a = key b → ∀ r, allowed r →
      observe a r = observe b r)
    (a b : Seed) (n : Nat) (s : S) (eq : key a = key b) :
    run request advance a n s = run request advance b n s :=
  replay_congr request advance allowed a b admission (key_sound a b eq) n s

-- Equal guard class alone is insufficient if exact data is also observed.
theorem guard_key_insufficient :
    guardObs (some 2) = guardObs (some 7) ∧
    (some 2 : Option Nat) ≠ some 7 := by decide

#print axioms positive_byte
#print axioms overwide
#print axioms zero_class
#print axioms unknown_class
#print axioms replay_congr
#print axioms factors_through_key
#print axioms guard_key_insufficient
end ObservationKey

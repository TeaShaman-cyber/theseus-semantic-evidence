import Std
namespace TraceSegments
-- Newest segment first; append order inside each segment is unchanged.
def flatten {A : Type} : List (List A) → List A
  | [] => []
  | x :: xs => flatten xs ++ x

theorem append_segment {A : Type} (xs : List (List A)) (x : List A) :
    flatten (x :: xs) = flatten xs ++ x := rfl

theorem fork_isolated {A : Type} (xs : List (List A)) (a b : List A) :
    flatten (a :: xs) = flatten xs ++ a ∧
    flatten (b :: xs) = flatten xs ++ b := ⟨rfl,rfl⟩

theorem flatten_length {A : Type} (xs : List (List A)) :
    (flatten xs).length = (xs.map List.length).sum := by
  induction xs with
  | nil => rfl
  | cons x xs ih => simp [flatten, ih, Nat.add_comm]

-- n snapshots containing one additional item each store this many entries.
def copied : Nat → Nat
  | 0 => 0
  | n+1 => copied n + (n+1)

theorem copied_twice (n : Nat) : 2 * copied n = n * (n+1) := by
  induction n with
  | zero => rfl
  | succ n ih =>
    simp only [copied, Nat.mul_add, ih, Nat.add_mul]
    omega

-- Iterative materialization visits segments oldest first, as in Python.
theorem iterative_flatten {A : Type} (xs : List (List A)) :
    xs.reverse.foldl (fun acc x => acc ++ x) [] = flatten xs := by
  induction xs with
  | nil => rfl
  | cons x xs ih =>
    simp [List.reverse_cons, List.foldl_append, ih, flatten]

#print axioms iterative_flatten
#print axioms append_segment
#print axioms fork_isolated
#print axioms flatten_length
#print axioms copied_twice
end TraceSegments

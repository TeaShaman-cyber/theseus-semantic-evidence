import Std
namespace PathPartition

def branch {S : Type} (p : S → Prop) (g : S → Bool) (b : Bool) : S → Prop :=
  fun s => p s ∧ g s = b

theorem split_cover {S : Type} (p : S → Prop) (g : S → Bool) (s : S) :
    p s ↔ branch p g true s ∨ branch p g false s := by
  constructor
  · intro hp
    cases h : g s with
    | false => exact Or.inr ⟨hp,h⟩
    | true => exact Or.inl ⟨hp,h⟩
  · intro h
    exact h.elim And.left And.left

theorem split_disjoint {S : Type} (p : S → Prop) (g : S → Bool) (s : S) :
    ¬ (branch p g true s ∧ branch p g false s) := by
  intro h
  have ht := h.1.2
  have hf := h.2.2
  rw [ht] at hf
  contradiction

theorem same_guard_no_flip {S : Type} (p : S → Prop) (g : S → Bool) (s : S) :
    ¬ branch (branch p g true) g false s := by
  intro h
  exact split_disjoint p g s ⟨h.1, ⟨h.1.1,h.2⟩⟩

def image {S T : Type} (f : S → T) (p : S → Prop) : T → Prop :=
  fun t => ∃ s, p s ∧ f s = t

theorem image_union {S T : Type} (p q : S → Prop) (f : S → T) (t : T) :
    image f (fun s => p s ∨ q s) t ↔ image f p t ∨ image f q t := by
  constructor
  · rintro ⟨s,h,he⟩
    exact h.elim (fun hp => Or.inl ⟨s,hp,he⟩) (fun hq => Or.inr ⟨s,hq,he⟩)
  · rintro (⟨s,h,he⟩ | ⟨s,h,he⟩)
    · exact ⟨s,Or.inl h,he⟩
    · exact ⟨s,Or.inr h,he⟩

def rectangular {A B : Type} (p : A → B → Prop) (a : A) (b : B) : Prop :=
  (∃ b', p a b') ∧ (∃ a', p a' b)

theorem rectangle_contains {A B : Type} (p : A → B → Prop) (a : A) (b : B) :
    p a b → rectangular p a b := by
  intro h
  exact ⟨⟨b,h⟩,⟨a,h⟩⟩

theorem rectangle_strict :
    rectangular (fun a b : Bool => a = b) true false ∧ ¬ (true = false) := by
  exact ⟨⟨⟨true,rfl⟩,⟨false,rfl⟩⟩,by decide⟩

def claim {S : Type} (finished frontier : S → Prop) (safe : S → Prop) : Prop :=
  ∀ s, finished s ∨ frontier s → safe s

theorem complete_claim {S : Type} (finished frontier safe : S → Prop)
    (hf : ∀ s, finished s → safe s) (he : ∀ s, ¬ frontier s) :
    claim finished frontier safe := by
  intro s h
  exact h.elim (hf s) (fun hn => False.elim (he s hn))

theorem finished_only_insufficient :
    (∀ s : Bool, s = true → s = true) ∧
      ¬ claim (fun s : Bool => s = true) (fun s : Bool => s = false)
        (fun s : Bool => s = true) := by
  refine ⟨fun _ h => h, ?_⟩
  intro h
  exact Bool.noConfusion (h false (Or.inr rfl))

#print axioms split_cover
#print axioms split_disjoint
#print axioms same_guard_no_flip
#print axioms image_union
#print axioms rectangle_contains
#print axioms rectangle_strict
#print axioms complete_claim
#print axioms finished_only_insufficient
end PathPartition

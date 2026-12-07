import Std
namespace ByteMemory

abbrev Byte := Fin 256
abbrev Key := Nat × Nat
abbrev Memory := Key → Option Byte

structure Write where
  space : Nat
  start : Nat
  width : Nat
  payload : Nat → Option Byte

def touches (w : Write) (k : Key) : Prop :=
  k.1 = w.space ∧ w.start ≤ k.2 ∧ k.2 < w.start + w.width

instance (w : Write) (k : Key) : Decidable (touches w k) := by
  unfold touches
  infer_instance

def store (m : Memory) (w : Write) : Memory :=
  fun k => if touches w k then w.payload (k.2 - w.start) else m k

def refines (a b : Memory) : Prop :=
  ∀ k v, b k = some v → a k = some v

def join (a b : Memory) : Memory :=
  fun k => if a k = b k then a k else none

theorem refines_refl (a : Memory) : refines a a := by
  intro k v h
  exact h

theorem refines_trans {a b c : Memory} (h : refines a b) (g : refines b c) :
    refines a c := by
  intro k v hv
  exact h k v (g k v hv)

theorem store_inside (m : Memory) (w : Write) (k : Key) (h : touches w k) :
    store m w k = w.payload (k.2 - w.start) := by
  simp [store, h]

theorem store_outside (m : Memory) (w : Write) (k : Key) (h : ¬ touches w k) :
    store m w k = m k := by
  simp [store, h]

theorem space_isolation (m : Memory) (w : Write) (k : Key) (h : k.1 ≠ w.space) :
    store m w k = m k := by
  apply store_outside
  intro ht
  exact h ht.1

theorem unknown_overwrite (m : Memory) (w : Write) (k : Key)
    (h : touches w k) (hu : w.payload (k.2 - w.start) = none) :
    store m w k = none := by
  rw [store_inside m w k h, hu]

theorem latest_write (m : Memory) (first last : Write) (k : Key)
    (h : touches last k) :
    store (store m first) last k = last.payload (k.2 - last.start) :=
  store_inside _ _ _ h

theorem disjoint_commute (m : Memory) (a b : Write)
    (h : ∀ k, touches a k → ¬ touches b k) :
    store (store m a) b = store (store m b) a := by
  funext k
  by_cases ha : touches a k
  · have hb := h k ha
    simp [store, ha, hb]
  · by_cases hb : touches b k <;> simp [store, ha, hb]

theorem join_left (a b : Memory) : refines a (join a b) := by
  intro k v h
  unfold join at h
  split at h
  · exact h
  · contradiction

theorem join_right (a b : Memory) : refines b (join a b) := by
  intro k v h
  unfold join at h
  split at h
  · rename_i he
    rw [← he]
    exact h
  · contradiction

theorem join_least (a b c : Memory) (ha : refines a c) (hb : refines b c) :
    refines (join a b) c := by
  intro k v h
  have ha' := ha k v h
  have hb' := hb k v h
  simp [join, ha', hb']

theorem store_monotone {a b : Memory} (h : refines a b) (w : Write) :
    refines (store a w) (store b w) := by
  intro k v hv
  by_cases ht : touches w k
  · simpa [store, ht] using hv
  · rw [store_outside a w k ht]
    exact h k v (by simpa [store, ht] using hv)

def writeRefines (a b : Write) : Prop :=
  a.space = b.space ∧ a.start = b.start ∧ a.width = b.width ∧
  ∀ i v, b.payload i = some v → a.payload i = some v

theorem store_payload_sound {a b : Memory} {x y : Write}
    (hm : refines a b) (hw : writeRefines x y) :
    refines (store a x) (store b y) := by
  have ht (k : Key) : touches x k ↔ touches y k := by
    simp [touches, hw.1, hw.2.1, hw.2.2.1]
  intro k v hv
  by_cases h : touches y k
  · have hx := (ht k).2 h
    rw [store_inside a x k hx, hw.2.1]
    exact hw.2.2.2 _ _ (by simpa [store, h] using hv)
  · have hx : ¬ touches x k := fun hh => h ((ht k).1 hh)
    exact hm k v (by simpa [store, h] using hv) |> fun hh => by
      simpa [store, hx] using hh

-- Nonempty family of possible exact post-states: no bottom/empty-set conflation.
def joinMany (first : Memory) (rest : List Memory) : Memory :=
  match rest with
  | [] => first
  | m :: ms => join first (joinMany m ms)

theorem joinMany_head (first : Memory) (rest : List Memory) :
    refines first (joinMany first rest) := by
  cases rest with
  | nil => exact refines_refl _
  | cons m ms => exact join_left _ _

theorem joinMany_member (first : Memory) (rest : List Memory) (m : Memory)
    (h : m ∈ rest) : refines m (joinMany first rest) := by
  induction rest generalizing first with
  | nil => simp at h
  | cons x xs ih =>
    simp only [List.mem_cons] at h
    change refines m (join first (joinMany x xs))
    apply refines_trans _ (join_right _ _)
    rcases h with rfl | hm
    · exact joinMany_head _ _
    · exact ih x hm

theorem joinMany_least (first : Memory) (rest : List Memory) (bound : Memory)
    (hf : refines first bound) (hr : ∀ m ∈ rest, refines m bound) :
    refines (joinMany first rest) bound := by
  induction rest generalizing first with
  | nil => exact hf
  | cons x xs ih =>
    change refines (join first (joinMany x xs)) bound
    apply join_least _ _ _ hf
    exact ih x (hr x (by simp)) (fun m hm => hr m (by simp [hm]))

def mayStore (m : Memory) (first : Write) (rest : List Write) : Memory :=
  joinMany (store m first) (rest.map (store m))

theorem mayStore_sound {a b : Memory} {actual selected first : Write}
    (rest : List Write) (hm : refines a b) (hw : writeRefines actual selected)
    (hs : selected = first ∨ selected ∈ rest) :
    refines (store a actual) (mayStore b first rest) := by
  apply refines_trans (store_payload_sound hm hw)
  unfold mayStore
  rcases hs with rfl | hs
  · exact joinMany_head _ _
  · apply joinMany_member
    exact List.mem_map.mpr ⟨selected, hs, rfl⟩

theorem mayStore_least (m bound : Memory) (first : Write) (rest : List Write)
    (hf : refines (store m first) bound)
    (hr : ∀ w ∈ rest, refines (store m w) bound) :
    refines (mayStore m first rest) bound := by
  unfold mayStore
  apply joinMany_least _ _ _ hf
  intro post hp
  rcases List.mem_map.mp hp with ⟨w, hw, rfl⟩
  exact hr w hw

#print axioms refines_refl
#print axioms refines_trans
#print axioms mayStore_sound
#print axioms mayStore_least
#print axioms store_inside
#print axioms store_outside
#print axioms space_isolation
#print axioms unknown_overwrite
#print axioms latest_write
#print axioms disjoint_commute
#print axioms join_left
#print axioms join_right
#print axioms join_least
#print axioms store_monotone
#print axioms store_payload_sound
#print axioms joinMany_head
#print axioms joinMany_member
#print axioms joinMany_least
end ByteMemory

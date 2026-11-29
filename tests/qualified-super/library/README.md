# Scala library super accessors

Run `python3 tests/qualified-super/library.py --check` from the repository root.
`--record` compiles each source with Scala 3.8.4, disassembles the accessor rows
implemented by the client class or inherited from its superclass, and runs its main. The JVM leg of NoStackTrace
uses `-Dscala.control.noTraceSuppression=true`. Each file defines its own C
and Main. The inventory gives every abstract accessor of both library versions
in declaration order within its trait.

| Witness | How C gets the trait | Accessor exercised |
| --- | --- | --- |
| BitSetOps | Inherited through mutable.BitSet | concat with a List. The reverse Int ordering uses BitSetOps.max's smallest-element branch. |
| BitSetDirect | Newly mixed through collection.BitSet, with Before providing diff | concat with a List takes the general iterable branch. Inspect max, min, intersect and diff as well. |
| LinearSeqOps | Newly mixed through LinearSeq, above AbstractSeq | sameElements with a Vector takes the non-linear-sequence branch. |
| SeqOps | Newly mixed through Seq | sizeCompare with a List calls lengthCompare(Iterable). concat(List(2)) calls appendedAll. Inspect the Int overload too. |
| SortedMap | Newly mixed above immutable.AbstractMap | equals with an ordinary Map uses the unsorted-map branch. |
| SortedSet | Newly mixed above immutable.AbstractSet | equals with an ordinary Set uses the unsorted-set branch. |
| SortedSetOps | Newly mixed through immutable.SortedSet | min with the reverse ordering selects last. Inspect both min and max. |
| IndexedSeq | Newly mixed through immutable.IndexedSeq | sameElements and canEqual with Lists use the non-indexed branches. |
| IndexedSeqOps | Newly mixed through immutable.IndexedSeq | slice(1, 2) of a two-element sequence takes a proper subrange. |
| StrictOptimizedSeqOps | Newly mixed alongside immutable.IndexedSeq | sorted delegates to super.sorted. |
| ArrayDequeOps | Inherited through mutable.ArrayDeque | sliding(1) counts windows on the two-element deque. |
| ArrayDequeDirect | Newly mixed above ArrayBuffer | sliding(1, 1) on a one-element buffer. |
| Cloneable | Newly mixed directly | copyMe calls clone, which invokes the Object implementation through its accessor. |
| CachedReverse | Sealed, outside mixin refused | Its field initializer calls super.reverse. Inspect the row on the trait. |
| NoStackTrace | Newly mixed above RuntimeException | fillInStackTrace calls through the accessor when suppression is disabled. |
| ArrayBuffer | SeqOps inherited through mutable.ArrayBuffer | sizeCompare(Int) on a one-element buffer. |
| AbstractSeq | SeqOps inherited through collection.AbstractSeq | sizeCompare(Int) on a one-element sequence. |

For the remaining BitSetOps branches, use an Ordering distinct from both
Ordering.Int and its reverse for max and min. Passing an ordinary Set to
intersect or diff takes their super branches. An ordinary Ordering distinct
from a sorted set's own ordering and its reverse likewise reaches the
SortedSetOps min and max accessors on a nonempty set. The member listings
include these methods even when the main takes a fast path.

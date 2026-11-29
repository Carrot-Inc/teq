// teq: --target jvm
// String derives from Comparable[String], so the two cannot be proved disjoint.
type M[X] = X match
  case String => 1
  case _ => 0

val v: M[Comparable[?]] = 0
// scalac E007 at 7:26:
// Found:    (0 : Int)
// Required: M[Comparable[?]]
//
// Note: a match type could not be fully reduced:
//
//   trying to reduce  M[Comparable[?]]
//   failed since selector Comparable[?]
//   does not match  case String => (1 : Int)
//   and cannot be shown to be disjoint from it either.
//   Therefore, reduction cannot advance to the remaining case
//
//     case _ => (0 : Int)
// expect: 7:27: error: Found:    0
// expect+ Required: M[Comparable[?]]
// expect+
// expect+ Note: a match type could not be fully reduced:
// expect+
// expect+   trying to reduce  M[Comparable[?]]
// expect+   failed since selector Comparable[?]
// expect+   does not match  case String => 1
// expect+   and cannot be shown to be disjoint from it either.
// expect+   Therefore, reduction cannot advance to the remaining case
// expect+
// expect+     case _ => 0

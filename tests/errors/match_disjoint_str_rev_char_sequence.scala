// teq: --target jvm
// String derives from CharSequence, so the two cannot be proved disjoint.
type M[X] = X match
  case String => 1
  case _ => 0

val v: M[CharSequence] = 0
// scalac E007 at 7:25:
// Found:    (0 : Int)
// Required: M[CharSequence]
//
// Note: a match type could not be fully reduced:
//
//   trying to reduce  M[CharSequence]
//   failed since selector CharSequence
//   does not match  case String => (1 : Int)
//   and cannot be shown to be disjoint from it either.
//   Therefore, reduction cannot advance to the remaining case
//
//     case _ => (0 : Int)
// expect: 7:26: error: Found:    0
// expect+ Required: M[CharSequence]
// expect+
// expect+ Note: a match type could not be fully reduced:
// expect+
// expect+   trying to reduce  M[CharSequence]
// expect+   failed since selector CharSequence
// expect+   does not match  case String => 1
// expect+   and cannot be shown to be disjoint from it either.
// expect+   Therefore, reduction cannot advance to the remaining case
// expect+
// expect+     case _ => 0

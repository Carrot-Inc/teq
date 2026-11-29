// teq: --target jvm
// String derives from Comparable[String], so the two cannot be proved disjoint.
final class Fin
type M[X] = X match
  case Comparable[String] => 1
  case _ => 0

val v: M[Fin | String] = 0
// scalac E007 at 8:25:
// Found:    (0 : Int)
// Required: M[Fin | String]
//
// Note: a match type could not be fully reduced:
//
//   trying to reduce  M[Fin | String]
//   failed since selector Fin | String
//   does not match  case Comparable[String] => (1 : Int)
//   and cannot be shown to be disjoint from it either.
//   Therefore, reduction cannot advance to the remaining case
//
//     case _ => (0 : Int)
// expect: 8:26: error: Found:    0
// expect+ Required: M[Fin | String]
// expect+
// expect+ Note: a match type could not be fully reduced:
// expect+
// expect+   trying to reduce  M[Fin | String]
// expect+   failed since selector Fin | String
// expect+   does not match  case Comparable[String] => 1
// expect+   and cannot be shown to be disjoint from it either.
// expect+   Therefore, reduction cannot advance to the remaining case
// expect+
// expect+     case _ => 0

// teq: --target jvm
// The literal widens to String, which derives from CharSequence, so the two cannot be proved disjoint.
final class Fin
type M[X] = X match
  case CharSequence => 1
  case _ => 0

val v: M[Fin | "s"] = 0
// scalac E007 at 8:22:
// Found:    (0 : Int)
// Required: M[Fin | ("s" : String)]
//
// Note: a match type could not be fully reduced:
//
//   trying to reduce  M[Fin | ("s" : String)]
//   failed since selector Fin | ("s" : String)
//   does not match  case CharSequence => (1 : Int)
//   and cannot be shown to be disjoint from it either.
//   Therefore, reduction cannot advance to the remaining case
//
//     case _ => (0 : Int)
// expect: 8:23: error: Found:    0
// expect+ Required: M[Fin | "s"]
// expect+
// expect+ Note: a match type could not be fully reduced:
// expect+
// expect+   trying to reduce  M[Fin | "s"]
// expect+   failed since selector Fin | "s"
// expect+   does not match  case CharSequence => 1
// expect+   and cannot be shown to be disjoint from it either.
// expect+   Therefore, reduction cannot advance to the remaining case
// expect+
// expect+     case _ => 0

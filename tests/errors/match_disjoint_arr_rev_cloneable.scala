// teq: --target jvm
// Array implements Cloneable on the JVM, but its JavaScript bases omit that interface.
type M[X] = X match
  case Array[Int] => 1
  case _ => 0

val v: M[Cloneable] = 0
// scalac E007 at 7:22:
// Found:    (0 : Int)
// Required: M[Cloneable]
//
// Note: a match type could not be fully reduced:
//
//   trying to reduce  M[Cloneable]
//   failed since selector Cloneable
//   does not match  case Array[Int] => (1 : Int)
//   and cannot be shown to be disjoint from it either.
//   Therefore, reduction cannot advance to the remaining case
//
//     case _ => (0 : Int)
// expect: 7:23: error: Found:    0
// expect+ Required: M[Cloneable]
// expect+
// expect+ Note: a match type could not be fully reduced:
// expect+
// expect+   trying to reduce  M[Cloneable]
// expect+   failed since selector Cloneable
// expect+   does not match  case Array[Int] => 1
// expect+   and cannot be shown to be disjoint from it either.
// expect+   Therefore, reduction cannot advance to the remaining case
// expect+
// expect+     case _ => 0

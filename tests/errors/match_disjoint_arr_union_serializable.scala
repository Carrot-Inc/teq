// teq: --target jvm
// Array implements Serializable on the JVM, but its JavaScript bases omit that interface.
final class Fin
type M[X] = X match
  case java.io.Serializable => 1
  case _ => 0

val v: M[Fin | Array[Int]] = 0
// scalac E007 at 8:29:
// Found:    (0 : Int)
// Required: M[Fin | Array[Int]]
//
// Note: a match type could not be fully reduced:
//
//   trying to reduce  M[Fin | Array[Int]]
//   failed since selector Fin | Array[Int]
//   does not match  case Serializable => (1 : Int)
//   and cannot be shown to be disjoint from it either.
//   Therefore, reduction cannot advance to the remaining case
//
//     case _ => (0 : Int)
// expect: 8:30: error: Found:    0
// expect+ Required: M[Fin | Array[Int]]
// expect+
// expect+ Note: a match type could not be fully reduced:
// expect+
// expect+   trying to reduce  M[Fin | Array[Int]]
// expect+   failed since selector Fin | Array[Int]
// expect+   does not match  case Serializable => 1
// expect+   and cannot be shown to be disjoint from it either.
// expect+   Therefore, reduction cannot advance to the remaining case
// expect+
// expect+     case _ => 0

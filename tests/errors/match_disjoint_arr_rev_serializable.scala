// teq: --target jvm
// Array implements Serializable on the JVM, but its JavaScript bases omit that interface.
type M[X] = X match
  case Array[Int] => 1
  case _ => 0

val v: M[java.io.Serializable] = 0
// scalac E007 at 7:33:
// Found:    (0 : Int)
// Required: M[Serializable]
//
// Note: a match type could not be fully reduced:
//
//   trying to reduce  M[Serializable]
//   failed since selector Serializable
//   does not match  case Array[Int] => (1 : Int)
//   and cannot be shown to be disjoint from it either.
//   Therefore, reduction cannot advance to the remaining case
//
//     case _ => (0 : Int)
// expect: 7:34: error: Found:    0
// expect+ Required: M[Serializable]
// expect+
// expect+ Note: a match type could not be fully reduced:
// expect+
// expect+   trying to reduce  M[Serializable]
// expect+   failed since selector Serializable
// expect+   does not match  case Array[Int] => 1
// expect+   and cannot be shown to be disjoint from it either.
// expect+   Therefore, reduction cannot advance to the remaining case
// expect+
// expect+     case _ => 0

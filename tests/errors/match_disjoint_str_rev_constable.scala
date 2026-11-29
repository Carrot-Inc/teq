// teq: --target jvm
// String implements Constable in the JDK, but its modeled bases omit that interface.
type M[X] = X match
  case String => 1
  case _ => 0

val v: M[java.lang.constant.Constable] = 0
// scalac E007 at 7:41:
// Found:    (0 : Int)
// Required: M[java.lang.constant.Constable]
//
// Note: a match type could not be fully reduced:
//
//   trying to reduce  M[java.lang.constant.Constable]
//   failed since selector java.lang.constant.Constable
//   does not match  case String => (1 : Int)
//   and cannot be shown to be disjoint from it either.
//   Therefore, reduction cannot advance to the remaining case
//
//     case _ => (0 : Int)
// expect: 7:42: error: Found:    0
// expect+ Required: M[Constable]
// expect+
// expect+ Note: a match type could not be fully reduced:
// expect+
// expect+   trying to reduce  M[Constable]
// expect+   failed since selector Constable
// expect+   does not match  case String => 1
// expect+   and cannot be shown to be disjoint from it either.
// expect+   Therefore, reduction cannot advance to the remaining case
// expect+
// expect+     case _ => 0

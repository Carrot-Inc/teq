// teq: --target jvm
// String implements ConstantDesc in the JDK, but its modeled bases omit that interface.
type M[X] = X match
  case String => 1
  case _ => 0

val v: M[java.lang.constant.ConstantDesc] = 0
// scalac E007 at 7:44:
// Found:    (0 : Int)
// Required: M[java.lang.constant.ConstantDesc]
//
// Note: a match type could not be fully reduced:
//
//   trying to reduce  M[java.lang.constant.ConstantDesc]
//   failed since selector java.lang.constant.ConstantDesc
//   does not match  case String => (1 : Int)
//   and cannot be shown to be disjoint from it either.
//   Therefore, reduction cannot advance to the remaining case
//
//     case _ => (0 : Int)
// expect: 7:45: error: Found:    0
// expect+ Required: M[ConstantDesc]
// expect+
// expect+ Note: a match type could not be fully reduced:
// expect+
// expect+   trying to reduce  M[ConstantDesc]
// expect+   failed since selector ConstantDesc
// expect+   does not match  case String => 1
// expect+   and cannot be shown to be disjoint from it either.
// expect+   Therefore, reduction cannot advance to the remaining case
// expect+
// expect+     case _ => 0

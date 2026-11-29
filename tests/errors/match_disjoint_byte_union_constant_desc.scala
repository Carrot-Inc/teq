// teq: --target jvm
// String implements ConstantDesc in the JDK, but its modeled bases omit that interface.
type M[X] = X match
  case java.lang.constant.ConstantDesc => 1
  case _ => 0

val v: M[java.lang.Byte | String] = 0
// scalac E007 at 7:36:
// Found:    (0 : Int)
// Required: M[Byte | String]
//
// Note: a match type could not be fully reduced:
//
//   trying to reduce  M[Byte | String]
//   failed since selector Byte | String
//   does not match  case java.lang.constant.ConstantDesc => (1 : Int)
//   and cannot be shown to be disjoint from it either.
//   Therefore, reduction cannot advance to the remaining case
//
//     case _ => (0 : Int)
// expect: 7:37: error: Found:    0
// expect+ Required: M[Byte | String]
// expect+
// expect+ Note: a match type could not be fully reduced:
// expect+
// expect+   trying to reduce  M[Byte | String]
// expect+   failed since selector Byte | String
// expect+   does not match  case ConstantDesc => 1
// expect+   and cannot be shown to be disjoint from it either.
// expect+   Therefore, reduction cannot advance to the remaining case
// expect+
// expect+     case _ => 0

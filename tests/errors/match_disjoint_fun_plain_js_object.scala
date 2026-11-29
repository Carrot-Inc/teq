// teq: --target js
// function_interface gives Scala functions the JavaScript interop parent scala.scalajs.js.Object, which scalac does not give them.
type M[X] = X match
  case scala.scalajs.js.Object => 1
  case _ => 0

val v: M[Int => Int] = 1
// scalac E007 at 7:23:
// Found:    (1 : Int)
// Required: M[Int => Int]
//
// Note: a match type could not be fully reduced:
//
//   trying to reduce  M[Int => Int]
//   failed since selector Int => Int
//   does not match  case scala.scalajs.js.Object => (1 : Int)
//   and cannot be shown to be disjoint from it either.
//   Therefore, reduction cannot advance to the remaining case
//
//     case _ => (0 : Int)
// expect: 7:24: error: Found:    1
// expect+ Required: M[Int => Int]
// expect+
// expect+ Note: a match type could not be fully reduced:
// expect+
// expect+   trying to reduce  M[Int => Int]
// expect+   failed since selector Int => Int
// expect+   does not match  case Object => 1
// expect+   and cannot be shown to be disjoint from it either.
// expect+   Therefore, reduction cannot advance to the remaining case
// expect+
// expect+     case _ => 0

// teq: --target js
// function_interface gives Scala functions the JavaScript interop parent scala.scalajs.js.Function, which scalac does not give them.
final class Fin
type M[X] = X match
  case scala.scalajs.js.Function => 1
  case _ => 0

val v: M[Fin | (Int => Int)] = 0
// scalac E007 at 8:31:
// Found:    (0 : Int)
// Required: M[Fin | (Int => Int)]
//
// Note: a match type could not be fully reduced:
//
//   trying to reduce  M[Fin | (Int => Int)]
//   failed since selector Fin | (Int => Int)
//   does not match  case scala.scalajs.js.Function => (1 : Int)
//   and cannot be shown to be disjoint from it either.
//   Therefore, reduction cannot advance to the remaining case
//
//     case _ => (0 : Int)
// expect: 8:32: error: Found:    0
// expect+ Required: M[Fin | Int => Int]
// expect+
// expect+ Note: a match type could not be fully reduced:
// expect+
// expect+   trying to reduce  M[Fin | Int => Int]
// expect+   failed since selector Fin | Int => Int
// expect+   does not match  case Function => 1
// expect+   and cannot be shown to be disjoint from it either.
// expect+   Therefore, reduction cannot advance to the remaining case
// expect+
// expect+     case _ => 0

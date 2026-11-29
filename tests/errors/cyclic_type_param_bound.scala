// Checking.checkNonCyclic reports E140 for cycles through a clause's type parameter bounds.
def f[X <: Y, Y <: X](a: X): X = a
def h[A <: B & C, B <: A, C <: A](a: A): A = a
def g[X >: X](a: X) = a
class K[X <: Y, Y <: X]
type F = [X <: Y, Y <: X] =>> Int
given gv[X <: Y, Y <: X]: Int = 1
def ok1[X <: Comparable[X]](a: X) = a
def ok2[X <: Comparable[Y], Y <: Comparable[X]](a: X) = a

// expect: 2:7: error: illegal cyclic type reference: upper bound Y of type X refers back to the type itself
// expect: 3:7: error: illegal cyclic type reference: upper bound B & C of type A refers back to the type itself
// expect: 4:7: error: illegal cyclic type reference: lower bound X of type X refers back to the type itself
// expect: 5:9: error: illegal cyclic type reference: upper bound Y of type X refers back to the type itself
// expect: 6:11: error: illegal cyclic type reference: upper bound Y of type X refers back to the type itself
// expect: 7:10: error: illegal cyclic type reference: upper bound Y of type X refers back to the type itself
// expect: 6 errors found

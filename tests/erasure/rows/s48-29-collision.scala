// observe check
package ps48_29_collision
trait T; class A extends T; class B extends T
class Probe { def f(x: Array[A] | Array[B]) = 1; def f(x: Array[T]) = 2 }

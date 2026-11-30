// observe check
package ps48_31
class H[A] { type X = Array[A] }; class Probe { def f(h:H[Int])(x:h.X) = 1; def f(h:H[Int])(x:Array[Int]) = 2 }

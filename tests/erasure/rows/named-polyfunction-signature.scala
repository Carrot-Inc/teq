// observe fromtasty pnamed_polyfunction_signature
package pnamed_polyfunction_signature
class E { def f(x: Int => Int): String = "m" }
extension (e: E) def f(x: [T] => T => String): String = "e" + x(3)
extension (n: Int) def f(x: String): String = x
def run(): String = E().f([T] => (x: T) => "e" + x)

// observe check
package ps48_3
class V(val n: Int) extends AnyVal
class Probe { def f(x: V): String = "value"; def f(x: Int): String = "int" }

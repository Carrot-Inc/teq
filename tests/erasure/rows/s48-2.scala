// observe check
package ps48_2
trait A
class Z
class Probe { def f(x: A & Z): String = "intersection"; def f(x: A): String = "trait" }

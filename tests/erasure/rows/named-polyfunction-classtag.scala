// observe jvm pnamed_polyfunction_classtag.Main
package pnamed_polyfunction_classtag
class E
extension (e: E) def h(x: Array[[T] => T => String]): Int = x.length
extension (n: Int) def h(x: Int): Int = x
object Main:
  def main(args: Array[String]): Unit = println(E().h(Array([T] => (y: T) => "a")))

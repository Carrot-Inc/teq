// observe members pnamed_refinement_names.Main$ f
package pnamed_refinement_names
trait A { def n: Int }
trait B { def n: Int }
object Main:
  def f(a: A { def n: Int }): String = "a"
  def f(b: B { def n: Int }): String = "b"
  def main(args: Array[String]): Unit =
    println(f(new A { def n = 1 }) + f(new B { def n = 2 }))

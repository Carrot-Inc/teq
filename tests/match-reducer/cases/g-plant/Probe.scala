// targets: interp jvm js
// The suite's green plant: every kind of cell (exit, diagnostics, codes, an inferred type, a client reading the product
// on both sides, a run on each target) agrees with scalac at master.
object Probe {
  class Box[+A](val value: A)
  type M[X] = X match { case Box[a] => a }
  def result: M[Box[Int]] = 1
  val inferred = result
  def main(args: Array[String]): Unit = println(inferred)
}

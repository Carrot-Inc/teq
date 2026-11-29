//> using platform jvm
// jars: valuequalifier-scalac hiddenowner-lib
// split-watch: jvm
import cell.Value
import surface.Exposed

type Refined = Value { type Mark = Int }

object Main:
  def id[A](a: A): A = a
  def read(v: Refined): Int = id(v).number()
  def main(args: Array[String]): Unit =
    println(read(new Value(Exposed.make()).asInstanceOf[Refined]))

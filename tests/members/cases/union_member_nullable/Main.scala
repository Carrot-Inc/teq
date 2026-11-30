//> using options -Yexplicit-nulls
import scala.language.unsafeNulls
trait A { type T = Int }
def read(x: A | Null)(v: x.T): Int = v
@main def run(): Unit = println(1)

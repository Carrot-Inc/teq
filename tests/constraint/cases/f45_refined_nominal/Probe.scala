object Main {
import scala.reflect.Selectable.reflectiveSelectable
trait A { def f[T <: CharSequence](x: T): CharSequence }
type B = A { def f[T <: String](x: T): String }
def get(x: B): String = x.f("ok")
def main(args: Array[String]): Unit = println("ok")
}

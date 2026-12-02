object Main {
import scala.reflect.Selectable.reflectiveSelectable
type A = { def f[T <: CharSequence](x: T): CharSequence }
type B = { def f[T <: String](x: T): String }
def get(x: A & B): String = x.f("ok")
def main(args: Array[String]): Unit = println("ok")
}

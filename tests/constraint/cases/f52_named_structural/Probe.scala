object Main {
import scala.reflect.Selectable.reflectiveSelectable
type A = { def f(left: Int): CharSequence }
type B = { def f(right: Int): String }
def get(x: A & B): String = x.f(right = 1)
def main(args: Array[String]): Unit = println("ok")
}

object Main {
import scala.reflect.Selectable.reflectiveSelectable
type A = { def f(implicit x: Int): CharSequence }
type B = { def f(x: Int): String }
def get(x: A & B): String = x.f(1)
def main(args: Array[String]): Unit = println("ok")
}

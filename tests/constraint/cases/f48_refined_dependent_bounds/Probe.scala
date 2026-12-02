object Main {
import scala.reflect.Selectable.reflectiveSelectable
type A = { def f[X, Y <: X](x: X, y: Y): X }
type B = { def f[U, V <: U](u: U, v: V): V }
def get(x: A & B): String = x.f("a", "b")
def main(args: Array[String]): Unit = println("ok")
}

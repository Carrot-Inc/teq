object Main {
trait Parent { def f[A <: CharSequence](a: A): CharSequence }
class Child extends Parent { override def f[A <: CharSequence](a: A): A = a }
val y = new Child().f("ok")
summon[y.type <:< String]
def main(args: Array[String]): Unit = println("ok")
}

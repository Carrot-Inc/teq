object Main {
trait TC[A]
given [A <: CharSequence]: TC[A] = new TC[A]{}
def f[A <: String](a: A)(using TC[A]): A = a
val y = f("ok")
summon[y.type <:< String]
def main(args: Array[String]): Unit = println("ok")
}

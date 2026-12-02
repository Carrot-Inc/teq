object Main {
object Nested {
  type Bound = String
  def f[A <: Bound](a: A): A = a
  val y = f("ok")
  summon[y.type <:< Bound]
}
def main(args: Array[String]): Unit = println("ok")
}

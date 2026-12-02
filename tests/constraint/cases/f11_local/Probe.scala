object Main {
def outer(): String = {
  def inner[A <: String](a: A): A = a
  val x = inner("ok")
  summon[x.type <:< String]
  x
}
val result = outer()
def main(args: Array[String]): Unit = println("ok")
}

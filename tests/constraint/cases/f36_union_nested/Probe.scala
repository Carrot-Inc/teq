object Main {
object N { def take[A, B >: String](x: A | B): List[A] = Nil }
val y = N.take("ok")
summon[y.type <:< List[Nothing]]
def main(args: Array[String]): Unit = println("ok")
}

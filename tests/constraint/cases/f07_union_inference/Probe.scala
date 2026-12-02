object Main {
def take[A](x: A | String): List[A] = Nil
val y = take("ok")
summon[y.type <:< List[Nothing]]
def main(args: Array[String]): Unit = println("ok")
}

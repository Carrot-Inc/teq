object Main {
 def empty[A]: List[A] = Nil
 def f(x: List[String], n: Int): String = "s"
 def f(x: List[Int], n: String): Int = 1
 val y = f(empty, "n")
 summon[y.type <:< Int]
}

object Main {
 def make[A](a: A): List[A] = List(a)
 val y: List[Int] | List[String] = make("x")
}

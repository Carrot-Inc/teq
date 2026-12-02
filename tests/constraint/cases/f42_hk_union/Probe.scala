object Main {
def take[F[_], G[X] >: List[X]](x: F[String] | G[String]): F[Int] = null.asInstanceOf[F[Int]]
val y = take(List("ok"))
val z: Nothing = y
def main(args: Array[String]): Unit = println("ok")
}

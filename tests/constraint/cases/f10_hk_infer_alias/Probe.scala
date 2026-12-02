object Main {
type Id[A] = A
def select[F[_], A](x: F[A], y: F[A]): F[A] = y
val y = select(List("x"), List("ok"))
summon[y.type <:< List[String]]
def main(args: Array[String]): Unit = println("ok")
}

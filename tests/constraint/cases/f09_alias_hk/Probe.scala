object Main {
type Id[A] = A
def map[F[_], A](x: F[A]): F[A] = x
val y = map[Id, String]("ok")
summon[y.type <:< String]
def main(args: Array[String]): Unit = println("ok")
}

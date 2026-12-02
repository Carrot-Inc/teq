object Main {
def applyF[F[_], A](x: F[A]): F[A] = x
val y = {
 class Local
 applyF(List(new Local))
}
val z: List[Any] = y
def main(args: Array[String]): Unit = println("ok")
}

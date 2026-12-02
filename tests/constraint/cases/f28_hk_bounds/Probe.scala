object Main {
trait C[F[_]]
def pick[F[X] <: Seq[X]](x: C[F]): C[F] = x
val y = pick(new C[List]{})
summon[y.type <:< C[List]]
def main(args: Array[String]): Unit = println("ok")
}

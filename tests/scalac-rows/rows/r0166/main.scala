trait Base[A]
class Wrong[A] extends Base[Int]
def accept[F[X] <: Base[List[X]]]: Int = 1
@main def run(): Unit = println(accept[Wrong])

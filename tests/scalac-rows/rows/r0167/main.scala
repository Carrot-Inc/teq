class Box[A]
type Small = [X <: String] =>> Box[List[X]]
def accept[F <: [X] =>> Box[List[X]]]: Int = 1
@main def run(): Unit = println(accept[Small])

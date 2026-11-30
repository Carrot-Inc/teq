class Box[A]
type Small = [X <: String] =>> Box[X]
def accept[F <: [X] =>> Box[X]]: Int = 1
@main def run(): Unit = println(accept[Small])

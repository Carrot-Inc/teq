trait A { type T; def get: T }
trait B
def read(x: (A { type T = String }) & B): String = (x: A & B).get
@main def run(): Unit = println(1)

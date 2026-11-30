trait A { type T; def get: T }
trait B
def check(x: A & B): String =
  (x.asInstanceOf[(A { type T = String }) & B]).get
@main def run(): Unit = println(1)

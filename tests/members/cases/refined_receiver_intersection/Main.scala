trait A { type T; def get: T }
trait B
inline def read(inline x: (A { type T = String }) & B): String = x.get
def check(x: A & B): String = read(x.asInstanceOf[(A { type T = String }) & B])
@main def run(): Unit = println(1)

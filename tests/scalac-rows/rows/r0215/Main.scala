trait A { type T; def get: T }
trait B
def bad(x: A { type T = String } & B): String = (x: A & B).get

object Main {
trait A { type E <: Array[CharSequence] }
trait B { type E <: Array[String] }
def f(h: A & B)(x: h.E) = x
def main(args: Array[String]): Unit = println("ok")
}

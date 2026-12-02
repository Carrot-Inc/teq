object Main {
trait A { type E <: Seq[CharSequence] }
trait B { type E <: List[String] }
def f(h: A & B)(x: h.E) = x
def main(args: Array[String]): Unit = println("ok")
}

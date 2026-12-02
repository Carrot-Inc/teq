object Main {
trait A { def f(left: Int): CharSequence }
trait B { def f(right: Int): String }
def get(x: A & B): String = x.f(right = 1)
def main(args: Array[String]): Unit = println("ok")
}

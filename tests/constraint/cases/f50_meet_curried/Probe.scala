object Main {
trait A { def f(x: Int)(y: String): CharSequence }
trait B { def f(x: Int)(y: String): String }
def get(x: A & B): String = x.f(1)("ok")
def main(args: Array[String]): Unit = println("ok")
}

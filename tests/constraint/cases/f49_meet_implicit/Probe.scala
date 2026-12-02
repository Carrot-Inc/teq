object Main {
trait A { def f(implicit x: Int): CharSequence }
trait B { def f(x: Int): String }
def get(x: A & B): String = x.f(1)
def main(args: Array[String]): Unit = println("ok")
}

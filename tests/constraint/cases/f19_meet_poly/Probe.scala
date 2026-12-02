object Main {
trait A { def f[T <: CharSequence](x: T): CharSequence }
trait B { def f[T <: String](x: T): String }
def get(x: A & B): String = x.f("ok")
def main(args: Array[String]): Unit = println("ok")
}

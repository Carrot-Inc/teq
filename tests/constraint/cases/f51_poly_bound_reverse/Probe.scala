object Main {
trait A { def f[X <: String](x: X): X }
trait B { def f[Y <: CharSequence](x: Y): Y }
def get(x: A & B): String = x.f("ok")
def main(args: Array[String]): Unit = println("ok")
}

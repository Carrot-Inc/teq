trait A { def m: String; println(m) }
trait B { val m: String; println(m) }
object X extends A with B { final val m = "x" }
class Held extends A with B { val m: String = "h" }
def a(x: A): String = x.m
def b(x: B): String = x.m
@main def main(): Unit = {
  println(a(X)); println(b(X)); println(X.m)
  val h = new Held; println(a(h)); println(b(h))
}

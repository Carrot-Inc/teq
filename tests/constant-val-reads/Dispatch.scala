trait A { def m: String; println("A=" + m) }
trait B { val m: String; println("B=" + m) }
object X extends A with B { final val m = "x" }
class Held extends A with B { val m: String = "h" }
class Mid extends A with B { final val m = "i" }
class Leaf extends Mid
enum E extends A with B { case One; final val m = "e" }
def a(v: A): String = v.m
def b(v: B): String = v.m
def local(s: String): A & B = {
  class Local extends A with B { final val m = "l"; def captured = s }
  val v = new Local
  println(v.captured)
  v
}
@main def main(): Unit = {
  println("X=" + a(X) + "/" + b(X) + "/" + X.m)
  val h = new Held; println("H=" + a(h) + "/" + b(h))
  val i = new Leaf; println("I=" + a(i) + "/" + b(i))
  val e = E.One; println("E=" + a(e) + "/" + b(e) + "/" + e.m)
  val n = new A with B { final val m = "n" }; println("N=" + a(n) + "/" + b(n))
  val l = local("capture"); println("L=" + a(l) + "/" + b(l))
}

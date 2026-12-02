trait TC[A,B]
object Outer { given evidence: TC[Int,String] = new TC[Int,String] {} }
object Main {
 import Outer.given
 def f = {
  given evidence[A]: TC[A,A] = new TC[A,A] {}
  summon[TC[Int,String]]
 }
}

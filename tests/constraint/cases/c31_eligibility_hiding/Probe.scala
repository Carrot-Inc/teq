trait TC[A,B]
object Outer { implicit val evidence: TC[Int,String] = new TC[Int,String] {} }
object Main {
 import Outer.*
 def f = {
  implicit def evidence[A]: TC[A,A] = new TC[A,A] {}
  summon[TC[Int,String]]
 }
}

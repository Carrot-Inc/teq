trait TC[A,B]
trait Parent { implicit val evidence: TC[Int,String] = new TC[Int,String] {} }
object Main extends Parent {
 def f = {
  implicit def evidence[A]: TC[A,A] = new TC[A,A] {}
  summon[TC[Int,String]]
 }
}

trait T { type Out }
trait Ev[A]
object Outer { implicit val ev:Ev[String]=new Ev[String] {} }
object Main {
 import Outer.*
 def f = {
  implicit def ev(using t:T):Ev[t.Out] = new Ev[t.Out] {}
  summon[Ev[String]]
 }
}

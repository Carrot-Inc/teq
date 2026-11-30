trait H { val m: String }
object X extends H { final val m = "x" }
val p: H = X
class Ann(val s: String) extends scala.annotation.StaticAnnotation
@Ann(X.m) class Marked
def defaulted(s: String = p.m): String = s
def direct(s: String = X.m): String = s
def stable(s: String): Boolean = s match { case p.m => true; case _ => false }
def exact(s: String): Boolean = s match { case X.m => true; case _ => false }
@main def main(): Unit = {
  val literal: X.m.type = "x"
  println(p.m); println(defaulted()); println(direct())
  println(stable("x")); println(exact("x"))
  println(summon[ValueOf[X.m.type]].value); println(literal)
  println(summon[ValueOf[p.m.type]].value)
}

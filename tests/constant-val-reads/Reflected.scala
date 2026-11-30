import scala.reflect.Selectable.reflectiveSelectable
trait H { val m: String }
object X extends H { final val m = "x" }
def byName(h: { val m: String }): String = h.m
@main def main(): Unit = println(byName(X))

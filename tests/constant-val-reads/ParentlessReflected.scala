import scala.reflect.Selectable.reflectiveSelectable
class C { final val m = "x" }
def read(c: { val m: String }): String = c.m
@main def main(): Unit = println(read(new C))

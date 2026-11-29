// A Unit val and a volatile Unit var, each read as a value before and after its initialiser runs: the val's getter
// gives the unit value whatever its field holds, the volatile var's reads its field.
def show(x: Any): String = if (x == null) "null" else "unit"
class A {
  def readVal: Any = plain
  def readVar: Any = volatile
  println(show(readVal))
  println(show(readVar))
  val plain: Unit = ()
  @volatile var volatile: Unit = ()
}
object Main { def main(args: Array[String]): Unit = {
  val a = new A
  println(show(a.readVal))
  println(show(a.readVar))
} }

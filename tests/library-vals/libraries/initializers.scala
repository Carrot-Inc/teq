package fixture
object Late {
  val a: Int = readN()
  val s: String = readS()
  val n: Int = 7
  val t: String = "ready"
  def readN(): Int = n
  def readS(): String = t
}
object A { val x: Int = B.y + 1 }
object B { val y: Int = A.x + 1 }
object Self {
  val same: Boolean = again() eq this
  val early: Int = again().later
  val later: Int = 9
  def again(): Self.type = Self
}
trait Before { val before: Int = read(); def read(): Int }
trait After { val n: Int = 7 }
object Mix extends Before with After { def read(): Int = n }
trait Root { println("root"); val r: Int = { println("r"); 1 } }
trait Left extends Root { println("left"); val l: Int = { println("l"); 2 } }
trait Right extends Root { println("right"); val q: Int = { println("q"); 3 } }
object Diamond extends Left with Right { println("diamond"); def touch(): Unit = () }
class Parent(val x: Int) { val bare: Int = x; val selected: Int = this.x; private val dead: Int = { println("dead"); 1 } }
class Child extends Parent(7) { override val x: Int = 9 }
object Constants { val early: Int = read(); final val k: 42 = { println("constant-rhs"); 42 }; def read(): Int = k }
object Lazies { var n: Int = 0; lazy val x: Int = { n += 1; if (n == 1) throw new RuntimeException("first"); 42 }; def touch(): Unit = () }

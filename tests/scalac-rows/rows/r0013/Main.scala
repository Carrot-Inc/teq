trait U extends Any { def canEqual(x: Any): Boolean = true }
case class V(x: Int) extends AnyVal with U { def canEqual(x: Int): Boolean = false }
object Main { def main(args: Array[String]): Unit = {
  val a: Any = V(1)
  val b: Any = V(1)
  println(a == b)
} }

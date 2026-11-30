trait T[A] { val x: A }
class Base { val x: Int = 7 }
class C extends Base with T[Int]
object Main { def main(args: Array[String]): Unit = {
  val c: T[Int] = new C
  println(c.x)
} }

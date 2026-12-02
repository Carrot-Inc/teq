class P(val x: Int); class C(x: Int) extends P(x)
object Main { def main(args: Array[String]): Unit = { println(new C(22).x) } }

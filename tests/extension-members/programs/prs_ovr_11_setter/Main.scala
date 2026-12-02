trait P { def x: Int; def x_=(v: Int): Unit }; class C extends P { var x: Int = 1 }
object Main { def main(args: Array[String]): Unit = { val p: P = new C; p.x = 22; println(p.x) } }

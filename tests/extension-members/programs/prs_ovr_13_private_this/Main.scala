class P { private[this] def f(x: Int): Int = 11; def call: Int = f(0) }; class C extends P { def f(x: Int): Int = 22 }
object Main { def main(args: Array[String]): Unit = { val c = new C; println(c.call); println(c.f(0)) } }

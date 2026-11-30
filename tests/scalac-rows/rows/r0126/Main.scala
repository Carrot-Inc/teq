class O { class I }
object Main { val o = new O; def f(x: Any): o.I = x.asInstanceOf[o.I]; def main(args: Array[String]): Unit = { try { println(f("wrong")) } catch { case _: ClassCastException => println("cast failed") } } }

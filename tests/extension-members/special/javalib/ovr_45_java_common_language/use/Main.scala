class X extends JMarker; class C extends JCommon { override def f[T <: Object & JMarker](x: T): Int = 22 }
object Main { def main(args: Array[String]): Unit = { println((new C: JCommon).f(new X)); println(new C().f(new X)) } }

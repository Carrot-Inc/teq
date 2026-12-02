object O { opaque type T = String; def make: T = "x" }; trait P { def f(x: O.T): Int = 11 }; class C extends P { override def f(x: O.T): Int = 22 }
object Main { def main(args: Array[String]): Unit = { println((new C: P).f(O.make)) } }

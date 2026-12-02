trait P { def f: Int = 11 }; class C extends P { override lazy val f: Int = 22 }
object Main { def main(args: Array[String]): Unit = { println((new C: P).f) } }

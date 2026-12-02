trait P { def f: AnyRef = "parent" }; class C extends P { override def f: String = "child" }
object Main { def main(args: Array[String]): Unit = { println((new C: P).f); println(new C().f) } }

class C extends JResult { override def f(): String = "child" }
object Main { def main(args: Array[String]): Unit = { println((new C: JResult).f()) } }

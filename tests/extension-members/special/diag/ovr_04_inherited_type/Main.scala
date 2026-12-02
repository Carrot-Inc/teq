trait A { type T <: String }; trait B { type T = Int }; class C extends A with B
object Main { def main(args: Array[String]): Unit = { println(1) } }

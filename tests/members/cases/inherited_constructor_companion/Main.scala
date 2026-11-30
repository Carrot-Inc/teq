trait A { class X(val n: Int); object X { def apply(s: String): X = new X(s.length) } }
object B extends A
@main def run(): Unit = { import B.*; println(X("ab").n) }

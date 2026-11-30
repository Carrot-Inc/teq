trait A { abstract class X(val n: Int);  }
object B extends A
@main def run(): Unit = { import B.*; println(X(2).n) }

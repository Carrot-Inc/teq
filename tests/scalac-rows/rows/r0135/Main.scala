class A derives CanEqual
class B
object Main { val b = new B; def f(a: A): Int = a match { case `b` => 1; case _ => 0 }; def main(args: Array[String]): Unit = println(f(new A)) }

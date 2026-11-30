case class Box[A <: String](a: A)
object Main { def f(x: Any): Int = x match { case Box(s) => s.length; case _ => 0 }; def main(args: Array[String]): Unit = println(f(Box("abc"))) }

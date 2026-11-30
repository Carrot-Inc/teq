class G[A,B]
object Main { def f(x: Any): Boolean = x.isInstanceOf[G[Int @unchecked, String]]; def main(args: Array[String]): Unit = println(f(new G[Int,Int])) }

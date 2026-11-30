class Box[A]
object Main { def f(x: Any): Boolean = x.isInstanceOf[Box[Any]]; def main(args: Array[String]): Unit = println(f(new Box[String])) }

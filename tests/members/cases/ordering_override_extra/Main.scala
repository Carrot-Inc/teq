trait OrderingWithContext extends Ordering[Int] { override def compare(x: Int, y: Int)(using Boolean): Int = 0 }
@main def run(): Unit = println(1)

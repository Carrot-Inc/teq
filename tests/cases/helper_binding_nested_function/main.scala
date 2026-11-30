object Main:
  def run(f: other.scala.Function1[Int, Int]): Int = f(6)

  def main(args: Array[String]): Unit =
    println(run(new other.scala.C))

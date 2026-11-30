object Main:
  def main(args: Array[String]): Unit =
    val f: PartialFunction[Int, Int] = { case 1 => 7 }
    println((new scala.runtime.PartialFunctionImpl).getClass.getName)
    println(f(1))

object Main:
  def main(args: Array[String]): Unit =
    try
      val zero = args.length
      println(1 / zero)
    catch case _: java.lang.ArithmeticException => println(7)

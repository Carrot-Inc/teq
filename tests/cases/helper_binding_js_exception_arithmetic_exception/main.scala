object Main:
  def main(args: Array[String]): Unit =
    try throw new lookalike.lang.ArithmeticException
    catch case _: lookalike.lang.ArithmeticException => println(7)
    try println(1 / args.length)
    catch
      case _: java.lang.ArithmeticException => println("runtime")
      case _: lookalike.lang.ArithmeticException => println("lookalike")

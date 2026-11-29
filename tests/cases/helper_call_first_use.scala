object Main:
  def first(): Any = { println("first"); throw new IllegalStateException() }
  def second(): Any = { println("second"); 1 }
  def main(args: Array[String]): Unit =
    try
      if first() == second() then println("equal")
    catch case _: IllegalStateException => println("caught")

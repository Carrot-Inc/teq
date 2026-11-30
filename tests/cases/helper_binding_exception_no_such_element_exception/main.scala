object Main:
  def main(args: Array[String]): Unit =
    try
      List.empty[Int].head
    catch case _: java.util.NoSuchElementException => println(7)

object Main:
  def call(f: scala.Function1[String, String]): String = f("root")

  def main(args: Array[String]): Unit =
    println(call(new scala.Suffix))

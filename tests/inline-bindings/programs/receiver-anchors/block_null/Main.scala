package probe
object Main:
  def main(args: Array[String]): Unit =
    println({ println("effect"); H.key }.get)

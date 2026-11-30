// A java.nio.file.StandardOpenOption constant may be assigned to Enum[?].
object Main:
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.nio.file.StandardOpenOption.READ
    println("Enum parent\t" + (x eq java.nio.file.StandardOpenOption.READ))

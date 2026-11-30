// A java.lang.ProcessBuilder.Redirect.Type constant may be assigned to Enum[?].
object Main:
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.lang.ProcessBuilder.Redirect.Type.PIPE
    println("Enum parent\t" + (x eq java.lang.ProcessBuilder.Redirect.Type.PIPE))

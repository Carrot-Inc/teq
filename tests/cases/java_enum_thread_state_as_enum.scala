// A java.lang.Thread.State constant may be assigned to Enum[?].
object Main:
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.lang.Thread.State.NEW
    println("Enum parent\t" + (x eq java.lang.Thread.State.NEW))

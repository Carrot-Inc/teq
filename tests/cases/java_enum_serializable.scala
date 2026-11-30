// java.lang.Enum implements java.io.Serializable.
object Main:
  def main(args: Array[String]): Unit =
    val e: java.lang.Enum[?] = java.util.concurrent.TimeUnit.DAYS
    val s: java.io.Serializable = e
    println("Serializable parent\t" + (s == e))

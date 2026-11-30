package reads.r080

object Main {
  def main(args: Array[String]): Unit = {
    val v = scala.reflect.`package`.ClassManifest
    println(v != null)
  }
}

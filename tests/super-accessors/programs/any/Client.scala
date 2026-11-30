import accessors.any._

class C extends T

object Main {
  def main(args: Array[String]): Unit = {
    val c = new C
    println(c.toString.startsWith("T>"))
    println(c.equals(c))
    println(c.equals(new C))
    println(c.hashCode == c.hashCode)
  }
}

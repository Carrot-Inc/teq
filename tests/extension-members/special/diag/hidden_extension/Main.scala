class C:
  extension (x: String) def length: Int = 12
object Main:
  def main(args: Array[String]): Unit =
    println(new C().length("s"))

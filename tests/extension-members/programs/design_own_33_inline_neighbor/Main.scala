class C:
  extension (x: Int) def f: Int = 20
  extension (x: String) inline def f: Int = 30
object Main:
  def main(args: Array[String]): Unit =
    val c = new C; import c.*; println(2.f); println("s".f)

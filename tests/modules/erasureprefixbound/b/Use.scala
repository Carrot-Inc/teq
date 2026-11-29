package erasureprefixbound

object Strings extends Box[String]:
  type X = String

object Use:
  def main(args: Array[String]): Unit =
    val lib = new Lib
    println(lib.read(Strings)("text"))
    println(lib.read(3))

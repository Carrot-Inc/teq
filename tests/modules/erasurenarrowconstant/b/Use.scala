package erasurenarrowconstant

object Use:
  def main(args: Array[String]): Unit =
    val lib = new Lib
    println(lib.byte(lib.small))
    println(lib.short(lib.wide))

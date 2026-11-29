package tags.erasurepure

object Use:
  def main(args: Array[String]): Unit =
    val lib = new Lib
    println(lib.left(null))
    println(lib.right(null))

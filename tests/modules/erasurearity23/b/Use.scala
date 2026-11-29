package erasurearity23

object Use:
  def main(args: Array[String]): Unit =
    val lib = new Lib
    println(lib.read((_, _, _, _, _, _, _, _, _, _, _, _, _, _, _, _, _, _, _, _, _, _, last) => last))
    println(lib.read(7))
    println(lib.poly(null))

package erasurebottomglb

object Use:
  def main(args: Array[String]): Unit =
    val lib = new Lib
    println(lib.left[Null, Ref](null))
    println(lib.right[Null, Ref](null))

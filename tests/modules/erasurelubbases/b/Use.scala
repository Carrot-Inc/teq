package erasurelubbases

object Use:
  def main(args: Array[String]): Unit =
    val lib = new Lib
    println(lib.ab(new A))
    println(lib.ba(new B))

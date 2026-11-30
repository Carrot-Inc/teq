extension (x: Int)
  def pick(y: String): String = "string"
  def pick(y: List[Int]): String = "list"
@main def test(): Unit = println(1.pick(null))

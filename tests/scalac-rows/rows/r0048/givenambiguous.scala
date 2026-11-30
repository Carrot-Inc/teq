trait Ops:
  extension (x: Int)
    def pick(y: String): String = "string"
    def pick(y: List[Int]): String = "list"
given Ops = new Ops {}
@main def test(): Unit = println(1.pick(null))

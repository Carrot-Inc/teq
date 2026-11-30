trait Holder[T <: List[Int]]:
  def get: T
val first: Holder[?] => Int = (x: Holder[?]) => x.get.head
@main def run(): Unit = println(first(new Holder[List[Int]] { def get = List(7) }))

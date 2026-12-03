object A:
  println("init A")
  opaque type X = Int
  val n = 20
  inline def go: () => Int =
    class L { def run = n }
    val l = new L
    () => l.run
object H:
  println("init H")
  lazy val a: A.type = { println("lazy A"); A }
@main def run(): Unit =
  val f = H.a.go
  println("built")
  println(f())

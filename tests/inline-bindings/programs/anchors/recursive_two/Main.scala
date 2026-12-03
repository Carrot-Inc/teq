object O:
  println("init O")
  opaque type X = Int
  val n = 10
  inline def go(inline depth: Int)(x: Int): Int =
    inline if depth == 0 then n + x
    else P.go(depth - 1)({ println("inner arg O"); x + 1 })
object P:
  println("init P")
  opaque type Y = Int
  val n = 20
  inline def go(inline depth: Int)(x: Int): Int =
    inline if depth == 0 then n + x
    else O.go(depth - 1)({ println("inner arg P"); x + 1 })
object H:
  println("init H")
  lazy val o: O.type = { println("lazy O"); O }
@main def run(): Unit =
  println({ println("block"); H.o }.go(3)({ println("arg"); 1 }))

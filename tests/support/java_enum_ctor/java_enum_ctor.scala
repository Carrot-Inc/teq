package ec

enum P(val x: Int) extends java.lang.Enum[P]:
  case A extends P(1)
  case B extends P(2)
enum R(val s: String) extends java.lang.Enum[R]:
  case C extends R("c")
enum Q extends java.lang.Enum[Q]:
  case D, E
enum S extends java.lang.Enum[S]:
  case F
  case G extends S

@main def enumCtors(): Unit =
  println(P.A.x)
  println(P.B.ordinal)
  println(R.C.name)
  println(Q.E.ordinal)
  println(S.G.ordinal)

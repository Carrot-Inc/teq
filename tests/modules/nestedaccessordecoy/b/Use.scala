package nestedaccessordecoy

@main def run(): Unit =
  val d = new Outer$Q.D
  println((d.read, d.b, d.nestedaccessordecoy$Outer$Q$Mid$$inline$Inner$$a$$b))

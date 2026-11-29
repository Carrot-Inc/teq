package d

@main def run(): Unit =
  println(List(u.Defs.f(-5), u.Defs.g(-5), u.Defs.h(-5)).mkString(" "))
  println(u.Defs.tagged(1))

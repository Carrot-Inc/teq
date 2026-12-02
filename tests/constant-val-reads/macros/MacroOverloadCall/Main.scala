@main def main(): Unit = {
  val c = new C
  println("macro " + Show.show)
  println("runtime " + s"${c.m(1)} ${(c: R).m} ${c.m}")
}

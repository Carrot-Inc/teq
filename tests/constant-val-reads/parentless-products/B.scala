package parentless
@main def main(): Unit = {
  val c = new C
  println(c.m)
  println("x" match { case c.m => "yes"; case _ => "no" })
}

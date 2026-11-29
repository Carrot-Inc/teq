package innersecondary

@main def run(): Unit =
  val outer = new Outer(3)
  println(new outer.Inner().total)

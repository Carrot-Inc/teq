@main def run(): Unit =
  val key = new java.lang.StringBuilder("same").toString
  val other: Any = new java.lang.StringBuilder("same").toString
  println(other.isInstanceOf[key.type])
  println(other match { case _: key.type => true; case _ => false })

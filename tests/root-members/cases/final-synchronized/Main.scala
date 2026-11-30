class Override:
  override def synchronized[A](body: A): A = body

@main def probe(): Unit = println("constructed")

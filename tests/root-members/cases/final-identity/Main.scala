class Override:
  override def eq(other: AnyRef): Boolean = true

@main def probe(): Unit = println("constructed")

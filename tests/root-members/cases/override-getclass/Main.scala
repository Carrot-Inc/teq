class Override:
  override def getClass(): Class[?] = classOf[Object]

@main def probe(): Unit = println("constructed")

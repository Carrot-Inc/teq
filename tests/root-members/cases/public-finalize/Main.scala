class Public:
  override def finalize(): Unit = println("finalized")

@main def probe(): Unit = new Public().finalize()

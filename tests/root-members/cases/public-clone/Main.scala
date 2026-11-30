class Copy(val n: Int) extends Cloneable:
  override def clone(): Copy =
    println("clone body")
    super.clone().asInstanceOf[Copy]

@main def probe(): Unit =
  val original = new Copy(7)
  val copy = original.clone()
  println(copy.n)
  println(copy ne original)

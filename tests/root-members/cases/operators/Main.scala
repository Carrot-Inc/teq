class Choices:
  def ==(other: Choices): Boolean =
    println("typed equality")
    true
  override def equals(other: Any): Boolean =
    println("virtual equals")
    false
  override def toString(): String = "Choices.toString"

@main def probe(): Unit =
  val ref = new Choices
  println(ref == ref)
  println((ref: Any) == ref)
  println("text=" + (ref: Any))

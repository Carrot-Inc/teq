class Hash:
  override def hashCode: Int = 42

class Text:
  override val toString = "text override"

@main def probe(): Unit =
  println(new Hash().hashCode)
  println(new Text().toString)

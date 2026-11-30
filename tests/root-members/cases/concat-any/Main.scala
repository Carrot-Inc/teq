class Token:
  override def toString(): String = "token"

@main def probe(): Unit =
  val ref: Any = new Token
  println("prefix=" + ref)
  println(ref + "=suffix")
  println(ref.isInstanceOf[Token])
  println(ref.asInstanceOf[Token].toString)

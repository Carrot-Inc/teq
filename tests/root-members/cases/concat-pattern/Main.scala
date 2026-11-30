class Token:
  override def toString(): String =
    println("Token.toString")
    "token"

@main def probe(): Unit =
  val ref: Any = new Token
  println("prefix=" + ref)
  println(ref.isInstanceOf[Token])
  println(ref.asInstanceOf[Token].toString)
  println(ref match
    case t: Token => t.toString
    case _ => "unmatched")

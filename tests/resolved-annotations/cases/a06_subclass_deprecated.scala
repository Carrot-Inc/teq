class Old(message: String, since: String) extends scala.deprecated(message, since)
object O { @Old("subclass", "1") def f = 1; def g = f }

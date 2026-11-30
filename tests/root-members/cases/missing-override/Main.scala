class Missing:
  def toString(): String = "missing"

@main def probe(): Unit = println(new Missing)

class Hit:
  def toString(number: Int): String = "toString(Int)"
  def ==(left: String, right: String): Boolean =
    println("==(String,String)")
    false

@main def probe(): Unit =
  val hit = new Hit
  println(hit.toString(1))
  println(hit.toString().startsWith("Hit@"))
  println(hit == hit)
  println(hit.==("left", "right"))

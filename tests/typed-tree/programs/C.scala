// a function returning a context function, applied to an argument and then to a given
object C {
  def m(f: Int => (String ?=> Int), x: Int)(using s: String): Int =
    f(x)(using s)
}

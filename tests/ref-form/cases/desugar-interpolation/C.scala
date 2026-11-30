package p

class C {
  def take(v: String): String = v
  val rhs: String = s"a${1}"
  val arg: String = take(s"a${1}")
}

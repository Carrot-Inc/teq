package p

class C {
  def take(v: Any => Unit): Any => Unit = v
  val rhs: Any => Unit = println
  val arg: Any => Unit = take(println)
}

// asInstanceOf to a supertype, to the same type and to a subtype of the parameter's type
object Casts {
  def up(x: String): Any = x.asInstanceOf[Any]
  def same(x: Int): Int = x.asInstanceOf[Int]
  def down(x: Any): String = x.asInstanceOf[String]
}

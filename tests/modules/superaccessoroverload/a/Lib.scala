package superaccessoroverload

trait Root:
  def m(x: Int): String
  def m(x: String): String

trait T extends Root:
  abstract override def m(x: Int): String = super.m(x) + "!"
  abstract override def m(x: String): String = super.m(x) + "?"

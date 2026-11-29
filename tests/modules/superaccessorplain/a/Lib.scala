package superaccessorplain

trait Root:
  def m: String

trait T extends Root:
  abstract override def m: String = super.m + "!"

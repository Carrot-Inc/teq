package ctorprior

object Use:
  def make(s: String): C = new C(s)()

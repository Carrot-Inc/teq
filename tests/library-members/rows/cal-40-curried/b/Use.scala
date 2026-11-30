package getterprior

object Use:
  def read(c: C): Int = c.read("abc")()

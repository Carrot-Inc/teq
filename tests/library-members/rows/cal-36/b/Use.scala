package erasedpriors

import scala.language.experimental.erasedDefinitions

object Use:
  def read(c: C, n: Int): Int = c.f(new Proof, n)()

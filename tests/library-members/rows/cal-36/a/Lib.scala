package erasedpriors

import scala.language.experimental.erasedDefinitions

class Proof extends scala.compiletime.Erased
class C:
  def f(proof: Proof, n: Int)(x: => Int = n): Int = x

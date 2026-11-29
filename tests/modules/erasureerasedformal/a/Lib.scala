package erasureerasedformal

import scala.language.experimental.erasedDefinitions

class Proof extends scala.compiletime.Erased

class Lib:
  def add(x: Int, proof: Proof, y: Int): Int = x + y

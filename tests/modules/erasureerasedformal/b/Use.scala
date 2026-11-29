package erasureerasedformal

import scala.language.experimental.erasedDefinitions

object Use:
  def main(args: Array[String]): Unit =
    println(new Lib().add(3, new Proof, 4))

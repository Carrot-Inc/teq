// jars: scala2-lib
package erasureprimitivebound2

import scala2lib.PrimitiveBound

object Use:
  def main(args: Array[String]): Unit =
    println(new PrimitiveBound().first[Int](Array(17)))

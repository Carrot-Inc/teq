// jars: erasure-lib
import erasure.{Aliased, Cell, ReferenceSlots}

object Main:
  def main(args: Array[String]): Unit =
    println(ReferenceSlots.aliased(new Aliased("alias")).x)
    println(ReferenceSlots.bounded(new Cell("bound")).x)

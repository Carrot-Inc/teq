package superaccessorarray

class Base extends java.util.AbstractCollection[String]:
  def size(): Int = 1
  def iterator(): java.util.Iterator[String] = java.util.Collections.singleton("array").iterator()

class Mixed extends Base with T

object Use:
  def main(args: Array[String]): Unit =
    println(new Mixed().toArray(new Array[String](0))(0))

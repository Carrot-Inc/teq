package superaccessorarray

trait T extends java.util.Collection[String]:
  abstract override def toArray[E <: Object](a: Array[E]): Array[E] =
    println("trait")
    super.toArray(a)

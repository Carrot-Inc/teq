package scala.runtime

class Arrays

object Arrays:
  // The JVM backend requires this member (Definitions.scala 524–526).
  def newArray[A](componentType: Class[?], returnType: Class[A], dimensions: Array[Int]): A =
    throw new AssertionError("user Arrays.newArray")

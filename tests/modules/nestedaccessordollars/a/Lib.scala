package nestedaccessordollars

object Outer$Q:
  trait Mid$$Inner:
    private val a$$b = 13
    inline def read: Int = a$$b
  class D extends Mid$$Inner

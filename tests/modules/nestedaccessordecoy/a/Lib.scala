package nestedaccessordecoy

object Outer$Q:
  trait Mid$$Inner:
    private val a$$b = 13
    def b: Int = 67
    def nestedaccessordecoy$Outer$Q$Mid$$inline$Inner$$a$$b: Int = 91
    inline def read: Int = a$$b

  class D extends Mid$$Inner

object RootCalls:
  inline def hash(value: Any): Int = value.##
  inline def identical(left: AnyRef, right: AnyRef): Boolean = left eq right
  inline def present(value: AnyRef | Null): Boolean = value ne null
  inline def text(value: Any): String = value.toString
  inline def stringTest(value: Any): Boolean = value.isInstanceOf[String]
  inline def stringCast(value: Any): String = value.asInstanceOf[String]

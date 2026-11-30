package scala.runtime

class jvm(code: String) extends scala.annotation.StaticAnnotation

@jvm("unknown_instruction")
private def sentinel(): Nothing = throw new AssertionError("user isArray")

private def isArray(xs: Any, level: Int): Boolean = sentinel()

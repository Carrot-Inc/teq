package scala.runtime

class jvm(code: String) extends scala.annotation.StaticAnnotation

@jvm("unknown_instruction")
private def sentinel(): Nothing = throw new AssertionError("user javaBytes")

private def javaBytes(value: Any): Any = sentinel()

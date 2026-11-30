package scala.runtime

class jvm(code: String) extends scala.annotation.StaticAnnotation

@jvm("unknown_instruction")
private def sentinel(): Nothing = throw new AssertionError("user array_length")

private def array_length(xs: Any): Int = sentinel()

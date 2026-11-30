package scala.runtime

class jvm(code: String) extends scala.annotation.StaticAnnotation

@jvm("unknown_instruction")
private def sentinel(): Nothing = throw new AssertionError("user array_clone")

private def array_clone(xs: Any): Any = sentinel()

package scala.runtime

class jvm(code: String) extends scala.annotation.StaticAnnotation

@jvm("unknown_instruction")
private def sentinel(): Nothing = throw new AssertionError("user array_apply")

private def array_apply(xs: Any, i: Int): Any = sentinel()

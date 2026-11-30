package scala.runtime

class jvm(code: String) extends scala.annotation.StaticAnnotation

@jvm("unknown_instruction")
private def sentinel(): Nothing = throw new AssertionError("user array_update")

private def array_update(xs: Any, i: Int, value: Any): Unit = sentinel()

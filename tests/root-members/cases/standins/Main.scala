def universalHash(value: Any): Int = value.##
def identical(left: AnyRef, right: AnyRef): Boolean = left eq right
def present(value: AnyRef | Null): Boolean = value ne null

@main def probe(): Unit =
  val ref = new Object
  println(universalHash(null))
  println(universalHash(1))
  println(identical(ref, ref))
  println(present(ref))
  println(present(null))

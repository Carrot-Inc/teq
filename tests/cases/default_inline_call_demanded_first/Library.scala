// Defaults holding an inline call, of a method and of a constructor, first needed from a file walked before this one
// while a macro of the run is called there.
object Library:
  inline def compare(a: Any, b: Any): Boolean = a == b
  def defaulted(a: Boolean = compare(7, 7L)): Boolean = a

class Box(val b: Boolean = Library.compare(7, 7L))

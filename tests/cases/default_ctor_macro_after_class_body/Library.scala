// A constructor's default expands its macro after the class's own statements: the companion made for the
// class's getters stands after the class, and the macro's counter shows the order.
class Library(val x: Int = Macros.next):
  val y = Macros.next
  def unused(): Library = new Library()

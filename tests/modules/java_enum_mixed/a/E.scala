package lib
trait Body:
  override def toString: String = "body"
enum E(val x: Int) extends java.lang.Enum[E]:
  case A extends E(2), Body
  case B extends E(3)
enum S extends java.lang.Enum[S]:
  case F
  case G extends S

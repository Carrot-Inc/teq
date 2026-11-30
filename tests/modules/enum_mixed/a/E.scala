package lib
trait Body:
  override def toString: String = "body"
enum E(val x: Int):
  case A extends E(2), Body
  case B extends E(3)
enum S:
  case F
  case G extends S

package lib
class A
class B
given A = A()
trait Body(using a: A, b: B)
enum E extends java.lang.Enum[E]:
  case K extends E with Body(using b = { println("b"); B() })()

package abiup
trait A:
  extension (x: Int) def f: Int
  extension (x: String) def f: Int
class B extends A:
  extension (x: String) def f: Int = 20
  extension (x: Int) def f: Int = 10

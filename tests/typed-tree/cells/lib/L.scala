// an inline method whose body binds a unary plus of its parameter and converts the local with toInt
package lib

object L {
  inline def g(x: Int): Int = { val r = +x; r.toInt }
}

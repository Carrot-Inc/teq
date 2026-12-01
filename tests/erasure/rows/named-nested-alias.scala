// observe members pnamed_nested_alias.Bottoms nested
package pnamed_nested_alias
class V(val x: Int) extends AnyVal
object Types:
  type U2[A] = A | A
  type N[A] = U2[A]
  type N2[A] = N[A]
class Bottoms:
  def nested(x: Types.N2[V]): Types.N2[V] = x
object Main:
  def main(args: Array[String]): Unit = println(new Bottoms().nested(new V(7)).x)

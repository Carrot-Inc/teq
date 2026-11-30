// observe members phierarchy.Probe focus
package phierarchy
class Probe[A <: java.util.ArrayList[String], B <: java.util.AbstractList[String]] {
  def focus(a: A, b: B): Int = 1
  def focus(x: A & B): Int = 2
}

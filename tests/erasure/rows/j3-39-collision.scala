// observe members pjava_array_list.Probe focus
package pjava_array_list
class Probe[A <: java.util.ArrayList[String], B <: java.util.AbstractList[String]] {
  def focus(x: A & B): Int = 1
}

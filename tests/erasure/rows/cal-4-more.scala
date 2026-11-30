// observe members pcal_4_more.Probe focus$default$1
package pcal_4_more
class Probe {
  def id[A](x: A): A = x
  def focus[A >: Null](x: A = id(null)): A = x
}

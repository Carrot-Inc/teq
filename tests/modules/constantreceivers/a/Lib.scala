// A field-less constant read through receivers the client's own code does not construct: a module object of the
// upstream module reached through its products, and an instance a library method makes; each read through the
// parent's type answers the trait's constant, the classes of each receiver checked when it is constructed.
package cr
trait R:
  val m: String
  def show: String = "show " + m
abstract class P extends R
trait K extends R:
  override final val m = "constant"
object O extends P with K
class C extends P with K
object Make:
  def made(): P = new C

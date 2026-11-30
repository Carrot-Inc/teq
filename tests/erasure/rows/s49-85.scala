// observe members ps49_85.Probe focus
package ps49_85
class Probe { def focus[T <: Tuple](x: Any) = x.asInstanceOf[Int *: T] }

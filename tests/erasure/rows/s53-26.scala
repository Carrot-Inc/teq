// observe class-constants ps53_26.Probe focus
package ps53_26
import scala.reflect.Selectable.reflectiveSelectable
type R = { def f(u: Unit): Int }
class Probe { def focus(r: R) = r.f(()) }

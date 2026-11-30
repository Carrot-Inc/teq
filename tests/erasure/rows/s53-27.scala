// observe class-constants ps53_27.Probe focus
package ps53_27
import scala.reflect.Selectable.reflectiveSelectable
type R = { def f(n: Nothing): Int }
class Probe { def focus(r: R, n: Nothing) = r.f(n) }

// observe members pnamed_function_xxl_opaque.Probe focus
package pnamed_function_xxl_opaque
object O:
  opaque type F = (Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int, Int) => Int
class Probe:
  def focus(f: O.F): O.F = f

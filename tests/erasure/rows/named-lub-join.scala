// observe members pnamed_lub_join.Probe focus
package pnamed_lub_join
class Probe:
  def focus(b: Boolean) = if b then "s" else Integer.valueOf(1)
  def focus(b: Boolean, l: Long) = if b then "s" else java.lang.Long.valueOf(l)
  def focus(b: Boolean, u: String | Integer): String | Integer = if b then "s" else u

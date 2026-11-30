package traitconstants

class Mixed extends Values
object Use:
  def sum(v: Values): Int = v.computed + v.count + v.literal

package secondarylayout

object Use:
  def secondary(o: Outer, x: Outer): o.Inner = new o.Inner(x)
  def asObject(o: Outer, x: Object): o.Inner = new o.Inner(x)
  def primary(o: Outer, x: Outer): o.Inner = new o.Inner(x, 1)
  def quiet(o: Outer, x: Object): AnyRef = new o.Quiet(x)

package outerlayout

object Use:
  def two(outer: Outer, explicit: Outer): outer.NeedsOuter = new outer.NeedsOuter(explicit, "x")
  def one(outer: Outer): outer.NeedsOuter = new outer.NeedsOuter("x")
  def noRead(outer: Outer, explicit: Outer): outer.NoRead = new outer.NoRead(explicit)

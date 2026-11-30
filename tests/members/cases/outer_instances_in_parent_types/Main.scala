trait O { type T; trait L { def left: T }; trait R { def right: T } }
class Both(val a: O, val b: O) extends a.L with b.R { def left: a.T = ???; def right: b.T = ??? }
def read(x: Both): x.a.T = x.left

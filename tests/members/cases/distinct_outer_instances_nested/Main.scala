trait O { type T; trait L { def left: T }; trait R { def right: T } }
class Container(val a: O, val b: O) { class Both extends a.L with b.R { def left: a.T = ???; def right: b.T = ??? } }
def read(c: Container)(x: c.Both): c.a.T = x.left

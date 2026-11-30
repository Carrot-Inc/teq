trait O { type T; trait L { def left: T }; trait R { def right: T } }
class Container(val a: O, val b: O) { abstract class Both extends a.L with b.R; def read(x: Both): a.T = x.left }

trait O { opaque type T = Int; def make: T = 1; def inside(x: T): Int = x }
def bad(a: O, b: O): b.T = a.make

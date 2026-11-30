object O { opaque type T <: String = String; def make: T = "ok"; def inside(x: T): Int = x.length }
def test: Int = O.make.length

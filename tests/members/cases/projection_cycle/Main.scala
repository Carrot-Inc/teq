trait A { type T <: B; trait B { type U <: T }; def read(x: T)(y: x.U): x.U = y }

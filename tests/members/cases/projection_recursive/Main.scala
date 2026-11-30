trait A { type T <: B { type U <: T }; trait B { type U <: B }; def read(x: T)(y: x.U): y.U = ??? }

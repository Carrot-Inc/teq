trait A { type T <: B; type U <: T; trait B { type X <: U }; def read(x: T)(y: x.X): y.X = ??? }

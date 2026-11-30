trait A { type T <: B { type T <: A.this.T }; trait B { type T <: B }; def read(x: T)(y: x.T): y.T = ??? }

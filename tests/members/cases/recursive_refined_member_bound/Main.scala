trait A { type T <: U; type U <: B { type T <: A.this.T }; trait B { type T <: B }; def read(x: T): x.T = ??? }

trait A { type T <: B; val b: T; trait B { type U <: b.U } ; def read(x: b.U): String = x.toString }

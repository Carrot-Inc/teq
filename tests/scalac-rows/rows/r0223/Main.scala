trait A[X] { type T = X }; trait B { self: A[Int] => val v: T = 42 }

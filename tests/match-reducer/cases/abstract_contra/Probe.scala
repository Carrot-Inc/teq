object Probe { trait Sink[-A]; type M[X] = X match { case Sink[a] => a }; def f[A <: Sink[String]](x: M[A]): String = x }

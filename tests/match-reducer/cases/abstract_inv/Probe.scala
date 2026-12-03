object Probe { class Inv[A]; type M[X] = X match { case Inv[a] => a }; def f[A <: Inv[String]](x: M[A]): String = x }

object Probe { class Box[A <: CharSequence]; type M[X] = X match { case Box[a] => a }; def f[A <: Box[String]](x: M[A]): String = x }

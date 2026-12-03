object Probe { class Inv[A]; type M[X] = X match { case Inv[a] => a }; def result[A <: Inv[String]]: M[A] = ??? }

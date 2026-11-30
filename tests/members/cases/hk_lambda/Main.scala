trait Box[A] { def get: A }
def use[F[X] <: Box[X]](x: F[String]): String = x.get
def direct(x: ([X] =>> Box[X])[String]): String = x.get

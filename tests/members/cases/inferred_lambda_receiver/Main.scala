trait Box[A] { def get: A }
def choose[T](x: T)(f: T => String): String = f(x)
def test(x: Box[String]): String = choose(x)(_.get)

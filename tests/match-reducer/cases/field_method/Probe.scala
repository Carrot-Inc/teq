object Probe { abstract class Box[+A] { def value: A }; type M[X] = X match { case Box[Int] => Int; case _ => String }; val x: M[Box[String]] = "ok" }

object Probe { abstract class Box[+A] { def _1: A }; type M[X] = X match { case Box[Int] => Int; case _ => String }; val x: M[Box[String]] = "ok" }

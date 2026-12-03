object Probe { class Phantom[+A]; type M[X] = X match { case Phantom[Int] => Int; case _ => String }; val x: M[Phantom[String]] = "ok" }

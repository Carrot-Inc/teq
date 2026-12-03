object Probe { type M[X] = X match { case java.util.ArrayList[a] => a }; val x: M[java.util.ArrayList[String]] = "ok" }

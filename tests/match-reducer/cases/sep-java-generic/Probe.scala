object Probe { type M[X] = X match { case JBox[a] => a }; val x: M[JBox[String]] = "ok"; val c = classOf[M[JBox[String]]] }

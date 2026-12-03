object Probe { type Loop[X] = X match { case String => Loop[X]; case _ => Int }; val x: Loop[String] = "ok" }

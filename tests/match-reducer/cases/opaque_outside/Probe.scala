object Defs { opaque type O = String }; object Probe { type M[X] = X match { case String => String; case _ => Int }; val x: M[Defs.O] = "ok" }

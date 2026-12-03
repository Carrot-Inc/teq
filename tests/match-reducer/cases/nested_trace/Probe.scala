object Probe { type Inner[X] = X match { case String => String }; type Outer[X] = Inner[X] match { case String => String; case _ => Int }; val x: Outer[Boolean] = 1 }

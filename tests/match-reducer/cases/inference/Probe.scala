object Probe { type M[X] = X match { case String => String; case _ => Int }; def f[A](a: A)(b: M[A]): M[A] = b; val result: String = f("ok")("yes") }

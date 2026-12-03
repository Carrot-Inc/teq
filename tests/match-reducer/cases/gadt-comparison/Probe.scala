enum Tag[A] { case Str extends Tag[String]; case Num extends Tag[Int] }
object Probe { type M[X] = X match { case String => String; case _ => Int }; def outer[A](t: Tag[A], x: M[A]): Unit = t match { case Tag.Str => { type R[X] = X match { case _ => String }; def result(v: M[A]): R[Int] = v; () }; case _ => () } }

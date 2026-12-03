//> using options -Werror
object Probe { type M[X] = X match { case Int => String }; def seed: M[String] = ???; val result = seed }

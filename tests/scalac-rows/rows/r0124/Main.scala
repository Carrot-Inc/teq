object Main { def f(c: Char): Int = c match { case 65536 => 1; case _ => 0 }; def main(args: Array[String]): Unit = println(f(0.toChar)) }

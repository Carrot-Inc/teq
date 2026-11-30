object Main { def f[T <: Char](x: T): Int = x.asInstanceOf[Int]; def main(args: Array[String]): Unit = println(f('A')) }

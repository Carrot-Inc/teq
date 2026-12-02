object Main { def main(args: Array[String]): Unit = { val c = new lib.C; println((c: lib.A[String]).f("x")) } }

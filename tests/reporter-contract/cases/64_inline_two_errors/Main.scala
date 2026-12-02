object Main { inline def f: Int = { scala.compiletime.error("first"); scala.compiletime.error("second"); 1 }; val x = f }

object A { inline def fail: Int = scala.compiletime.error("inline failed"); val x = fail }

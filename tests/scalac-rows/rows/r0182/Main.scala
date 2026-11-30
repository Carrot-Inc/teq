class nowarn extends scala.annotation.StaticAnnotation; object Main { @nowarn private def f: Int = 1; def main(args: Array[String]): Unit = println("ok") }

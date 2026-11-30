def kind(xs: Int*): Unit = println(xs.getClass.getName)
@main def probe(): Unit = kind(1)

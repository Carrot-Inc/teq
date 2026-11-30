def K: Int = 1
@main def probe(): Unit = println(1 match { case K => "yes"; case _ => "no" })

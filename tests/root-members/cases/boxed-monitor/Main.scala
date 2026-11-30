@main def probe(): Unit = println(1.synchronized(2))

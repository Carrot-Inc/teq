def receiverClass(a: String): Class[? <: Int] = a.getClass[Int]()

@main def probe(): Unit = println(receiverClass("abc").getName)

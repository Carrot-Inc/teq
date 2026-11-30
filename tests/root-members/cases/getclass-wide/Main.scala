def receiverClass(a: String): Class[? <: Any] = a.getClass[Any]()

@main def probe(): Unit = println(receiverClass("abc").getName)

def receiverClass(a: "hello"): Class[? <: "hello"] = a.getClass

@main def probe(): Unit = println(receiverClass("hello").getName)

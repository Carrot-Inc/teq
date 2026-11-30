// observe jvm ps49_44.Main
package ps49_44
object O { opaque type I = Int; def f(x: Any) = x.asInstanceOf[Array[? <: I]] }
object Main { def main(args: Array[String]): Unit = println(O.f(Array(7)).getClass.getName) }

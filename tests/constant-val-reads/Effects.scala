trait H { val m: Int; println("ctor=" + m) }
class X extends H { final val m: 2 = { println("effect"); 2 } }
@main def main(): Unit = { val x: H = new X; println(x.m) }

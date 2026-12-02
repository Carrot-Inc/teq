trait R[A] { def m: A; println(m.isInstanceOf[Float]) }
class C extends R[Float] { final val m = 1.25f }
@main def main(): Unit = { new C; () }

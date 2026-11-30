class Middle { final val m = "x" }
class Bottom extends Middle { override val m: String = "y" }
@main def main(): Unit = println((new Bottom: Middle).m)

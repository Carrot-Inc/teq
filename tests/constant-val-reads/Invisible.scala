trait H { val m: String }
object X extends H { final val m = "x" }
def discarded(h: H): Unit = { h.m; () }
def untaken(h: H, take: Boolean): Unit = { if take then println(h.m) }
@main def main(): Unit = { discarded(X); untaken(X, false); println("ok") }

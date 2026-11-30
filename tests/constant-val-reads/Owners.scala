trait H { val m: String; println("ctor=" + m) }
class Mid extends H { final val m = "i" }
class Leaf extends Mid
enum E extends H { case One; final val m = "e" }
def read(h: H): String = h.m
def local(s: String): H = {
  class Local extends H { final val m = "l"; def captured = s }
  val l = new Local; println(l.captured); l
}
@main def main(): Unit = {
  println(read(new Leaf)); println(read(E.One)); println(E.One.m)
  println(read(new H { final val m = "n" })); println(read(local("capture")))
}

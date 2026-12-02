trait R { val m: Int }
trait K extends R { final val m = 4 }
class C extends R { final val m = 7; def m(x: Int): Int = 99 }
class D extends K
inline def readInline(r: R): Int = r.m
transparent inline def readTransparent(r: R): Int = r.m
inline def readConst(inline r: R): Int = r.m
@main def main(): Unit = {
  println("inline " + readInline(new C))
  println("transparent " + readTransparent(new C))
  println("inline-param " + readConst(new C))
  println("trait inline " + readInline(new D))
  println("trait transparent " + readTransparent(new D))
}

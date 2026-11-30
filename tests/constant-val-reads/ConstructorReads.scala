class P(val m: String) {
  println("param=" + m)
  println("getter=" + this.m)
}
class C extends P("parent") { override final val m = "constant" }
def read(p: P): String = p.m
@main def main(): Unit = println("read=" + read(new C))

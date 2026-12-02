object Main {
trait A { def f(x: AnyRef)(y: x.type): CharSequence }
trait B { def f(z: AnyRef)(w: z.type): String }
def get(x: A & B)(a: AnyRef): String = x.f(a)(a)
def main(args: Array[String]): Unit = println("ok")
}

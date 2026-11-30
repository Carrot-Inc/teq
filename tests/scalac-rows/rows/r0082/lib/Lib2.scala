package fakepkg.scala {
  class Context { def s(xs: Any*): String = "custom" }
  object StringContext { def apply(parts: String*): Context = new Context() }
}
package probepkg {
 object More {
   def interpolation(): String = fakepkg.scala.StringContext("x").s()
   def localDefault(): Int = { def f(x: Int = 7): Int = x; f() }
   def parent(): Int = {
     class Base(val a: Int, val b: Int)
     class Child extends Base(b = 3, a = 2)
     new Child().a
   }
 }
}

// liftBindings' shapes without a comprehension (Inlines.inlineCall, Inlines.scala 152-179): a receiver block's
// statements, an Inlined receiver's bindings, through Apply, TypeApply and Select, lifted once around the call.
class Box(val v: Int):
  inline def twice: Int = v + v
  inline def show[T](x: T): String = s"$v:$x"

inline def outer(b: Box): Int = b.twice
inline def mk(n: Int): Box = { println(s"mk $n"); Box(n) }

@main def test(): Unit =
  println({ println("receiver 1"); Box(1) }.twice)
  println(outer({ println("argument 2"); Box(2) }))
  println({ println("receiver 3"); Box(3) }.show[String]("s"))
  println(mk(4).twice)
  println({ println("outer 5"); { println("inner 5"); Box(5) } }.twice)

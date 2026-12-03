package p42
@j.R(1) @j.R(2) class C
object Main:
  def f(e: j.E): () => Int = () => e.n()
  def main(args: Array[String]): Unit =
    println(f(j.E.B)())
    println(classOf[C].getAnnotationsByType(classOf[j.R]).length)


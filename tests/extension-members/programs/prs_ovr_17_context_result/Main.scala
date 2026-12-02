trait P { def f: Int ?=> Int = summon[Int] }; class C extends P { override def f: Int ?=> Int = summon[Int] + 1 }
object Main { def main(args: Array[String]): Unit = { val p: P = new C; println(p.f(using 21)) } }

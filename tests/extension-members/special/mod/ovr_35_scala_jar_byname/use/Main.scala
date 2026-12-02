object Main { def main(args: Array[String]): Unit = { val c = new lib.D; println(c.f(0)); println((c: lib.P).f(0)) } }

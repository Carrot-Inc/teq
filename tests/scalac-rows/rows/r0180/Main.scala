trait C1[A] { def n: Int }; trait C2[A] { def n: Int }; object Main { def f[A: C1: C2]: Int = summon[C1[A]].n; def main(args: Array[String]): Unit = println("ok") }

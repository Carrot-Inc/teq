trait T { def f: Int }; class A extends T { override def f: String = "x"; inline val x: Int = 1 }

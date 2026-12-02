class C { def +=(x: Int): Unit = (); def +(x: Int): String = "wrong alternate" }; object Main { var c = new C; c += { implicit def f(x: Int): String = x.toString; 1 } }

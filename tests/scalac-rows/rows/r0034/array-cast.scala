@main def run(): Unit = { val x: Any = "a"; try { x.asInstanceOf[Array[Int]]; () } catch { case e: ClassCastException => println(e.getMessage) } }

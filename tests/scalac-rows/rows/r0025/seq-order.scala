class S extends scala.collection.immutable.AbstractSeq[Int] { def length: Int = 2; def apply(i: Int): Int = { println("get" + i); i }; override def iterator: Iterator[Int] = { println("iterator"); Iterator(0, 1) } }
@main def run(): Unit = { val x: Seq[Int] = new S; println(x match { case Seq(9, _) => 1; case _ => 0 }) }

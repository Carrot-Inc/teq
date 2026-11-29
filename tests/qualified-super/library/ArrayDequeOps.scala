class C extends scala.collection.mutable.ArrayDeque[Int]
object Main { def main(args: Array[String]): Unit = { val c = new C; c.addOne(1); c.addOne(2); println(c.sliding(1).size) } }

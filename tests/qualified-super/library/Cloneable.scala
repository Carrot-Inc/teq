class C extends scala.collection.mutable.Cloneable[C] { def copyMe: C = clone() }
object Main { def main(args: Array[String]): Unit = { println(new C().copyMe.getClass.getName) } }

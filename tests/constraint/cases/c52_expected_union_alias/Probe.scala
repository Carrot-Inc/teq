object Main {
 type Target=List[Int]|List[String]
 def make[A](a:A):List[A]=List(a)
 val y:Target=make("x")
}

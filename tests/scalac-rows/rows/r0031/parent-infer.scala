trait A[T]
trait B[T] extends A[List[T]]
@main def run(): Unit = { val a: A[List[Int]] = new B {}; println("accepted") }

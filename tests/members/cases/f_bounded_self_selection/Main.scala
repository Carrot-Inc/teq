trait A[T <: A[T]] { self: T => def value: Int; def read: Int = self.value }
class B extends A[B] { def value = 7 }
@main def run(): Unit = println(new B().read)

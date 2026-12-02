object Main {
trait A[T] { type X <: T }
trait B { type X <: String }
def get[T <: CharSequence](x: A[T] & B)(y: x.X): String = y
def main(args: Array[String]): Unit = println("ok")
}

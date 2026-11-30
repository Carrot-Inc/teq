trait Chain {
  type T1 <: String
  type T2 <: T1
  def size(x: T2): Int = x.length
}
@main def run(): Unit = println(1)

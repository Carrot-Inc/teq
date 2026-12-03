package p24
object Main:
  def f(): () => Int =
    @volatile var x: Int = 1
    () => {x += 1; x}
  def main(args: Array[String]): Unit = println(f()())

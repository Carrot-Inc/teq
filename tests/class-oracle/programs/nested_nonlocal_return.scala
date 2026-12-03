package p28
object Main:
  def f(): Int =
    def local(): Int = {List(1).foreach(x => return 24); 0}
    local()
  def main(args: Array[String]): Unit = println(f())

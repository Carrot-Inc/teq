//> using platform jvm
object Main:
  def left(): Any = { println("left"); 1 }
  def right(): Any = { println("right"); throw new IllegalStateException() }
  def compare(lock: AnyRef): Unit =
    try lock.synchronized { println(left() == right()) }
    catch case _: IllegalStateException => println("caught")
    println(Thread.holdsLock(lock))
    lock.synchronized { println(Thread.holdsLock(lock)) }
  def main(args: Array[String]): Unit = compare(new Object)

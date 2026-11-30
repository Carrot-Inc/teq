// A java.lang.Thread.State constant reports its declaring enum.
object Main:
  def main(args: Array[String]): Unit =
    println("declaring class\t" + (java.lang.Thread.State.NEW.getDeclaringClass == classOf[java.lang.Thread.State]))

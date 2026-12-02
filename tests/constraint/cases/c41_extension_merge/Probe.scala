trait First[A] { extension(x: A => A) def select(y:A): Int }
trait Second { extension(x: Int => 1) def select(y:Int): Int }
object Main {
 given generic[A]: First[A] with { extension(x: A => A) def select(y:A):Int = 1 }
 given precise: Second with { extension(x: Int => 1) def select(y:Int):Int = 2 }
 val f: Int => 1 = _ => 1
 val y = f.select(1)
 def main(args:Array[String]):Unit = println(y)
}

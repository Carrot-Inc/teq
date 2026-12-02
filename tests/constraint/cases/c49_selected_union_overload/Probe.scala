class Box[A]
object Main {
 def pick[A,B >: String](x:A|B):Box[A]=new Box[A]
 def use(x:Box[Nothing], n:Int):String="base"
 def use(x:Box[String], n:String):Int=1
 val y=use(pick("x"),1)
 summon[y.type <:< String]
}

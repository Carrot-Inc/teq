trait Base
transparent trait Tag
class Box[A]
object Main {
 def box[A <: Tag](a:A):Box[A]=new Box[A]
 def source:Base & Tag= ???
 def use(x:Box[Base & Tag], n:Int):String="base"
 def use(x:Box[String], n:String):Int=1
 val y=use(box(source),1)
}

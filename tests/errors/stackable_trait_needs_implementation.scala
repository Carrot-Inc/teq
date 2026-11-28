trait Base { def m: Int }
trait Stack extends Base { abstract override def m: Int = super.m }
class Full extends Stack
@main def run(): Unit = println("ok")
// expect: 3:7: error: class Full needs to be abstract, since def m: Int in trait Base is not defined
// absent: 3:7: error: Member method m of mixin trait Stack is missing a concrete super implementation in class Full.

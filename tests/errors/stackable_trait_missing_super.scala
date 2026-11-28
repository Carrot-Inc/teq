trait Base { def m: Int }
trait Stack extends Base { abstract override def m: Int = super.m }
abstract class Partial extends Stack
@main def run(): Unit = println("ok")
// expect: 3:16: error: Member method m of mixin trait Stack is missing a concrete super implementation in class Partial.

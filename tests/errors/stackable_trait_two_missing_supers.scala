trait Base { def m: Int; def n: Int }
trait Stack extends Base { abstract override def m: Int = super.m; abstract override def n: Int = super.n }
abstract class Partial extends Stack
@main def run(): Unit = println("ok")
// expect: 3:16: error: Member method m of mixin trait Stack is missing a concrete super implementation in class Partial.
// absent: 3:16: error: Member method n of mixin trait Stack is missing a concrete super implementation in class Partial.

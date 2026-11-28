trait Stack extends Parent { def twice: Int = super.size("a", "b") }
class Both extends Parent with Stack
@main def run(): Unit = println(new Both().twice)
// expect: 2:7: error: Member method size of mixin trait Stack is missing a concrete super implementation in class Both.

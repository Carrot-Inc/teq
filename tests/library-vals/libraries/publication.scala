package fixtures.publication

class Parent { println(Published eq null) }
object Published extends Parent { println("body") }

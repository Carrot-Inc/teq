package fixtures.dropped_private

class Stock { private val unused = { println("dead"); 1 }; def touch(): Unit = () }

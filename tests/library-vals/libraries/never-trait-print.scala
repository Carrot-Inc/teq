package fixtures.never_trait_print

trait Contents { val unread: Int = { println("unread"); 1 } }
object Stock extends Contents { def touch: Int = 3 }

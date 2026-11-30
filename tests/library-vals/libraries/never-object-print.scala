package fixtures.never_object_print

object Stock { val unread: Int = { println("unread"); 1 }; def touch: Int = 3 }

package fixtures.never_object_write

object State { var n = 0; var writes = 0 }
object Stock { val unread: Int = { State.n = 17; State.writes += 1; 1 }; def touch: Int = 3 }

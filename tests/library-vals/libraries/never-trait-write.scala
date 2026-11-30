package fixtures.never_trait_write

object State { var n = 0; var writes = 0 }
trait Contents { val unread: Int = { State.n = 17; State.writes += 1; 1 } }
object Stock extends Contents { def touch: Int = 3 }

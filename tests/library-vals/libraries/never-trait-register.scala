package fixtures.never_trait_register

object State { val entries = scala.collection.mutable.ArrayBuffer.empty[Int] }
trait Contents { val unread: Int = { State.entries += 17; 1 } }
object Stock extends Contents { def touch: Int = 3 }

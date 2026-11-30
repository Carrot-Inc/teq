package fixtures.never_object_register

object State { val entries = scala.collection.mutable.ArrayBuffer.empty[Int] }
object Stock { val unread: Int = { State.entries += 17; 1 }; def touch: Int = 3 }

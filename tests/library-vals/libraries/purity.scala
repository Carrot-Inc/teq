package fixtures.purity

object Pure { val n = 1 }
object Loud { println("loud"); val n = 1 }
object Holder { private val a = Pure; private val b = Loud; def touch(): Unit = () }

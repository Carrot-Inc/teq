import lib.*
object UnionClient { val y=Lib.pick("x"); summon[y.type <:< List[Nothing]] }

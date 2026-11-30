object Shelf { val n = 1 }
object Producer { def path = Shelf }
object Consumer { def result: Producer.path.type = Shelf }

object Shelf
object Producer { final val path = Shelf }
object Consumer { def result: Producer.path.type = Shelf }

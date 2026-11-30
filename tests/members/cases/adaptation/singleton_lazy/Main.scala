object Shelf
object Producer { lazy val path = Shelf }
object Consumer { def result: Producer.path.type = Shelf }

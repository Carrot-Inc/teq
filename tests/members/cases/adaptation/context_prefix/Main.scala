class Shelf
object Producer { def path(using Int): Shelf = new Shelf }
object Consumer { given Int = 1; def result: Producer.path.type = ??? }

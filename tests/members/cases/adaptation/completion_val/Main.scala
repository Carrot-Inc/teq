object Shelf { val n = 1 }
object Producer { val path = Shelf }
object Consumer { import Producer.path.*; val result = n }

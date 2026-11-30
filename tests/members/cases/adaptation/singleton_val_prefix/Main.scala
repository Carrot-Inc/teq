object Shelf
object Box { val alias: Shelf.type = Shelf }
object Stock { val box: Box.type = Box }
def result: Stock.box.alias.type = Shelf

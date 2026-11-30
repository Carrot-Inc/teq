object Shelf
object Box { val alias: Shelf.type = Shelf }
object Stock { def box: Box.type = Box }
def result: Stock.box.alias.type = Shelf

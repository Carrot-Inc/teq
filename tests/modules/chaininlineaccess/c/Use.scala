package chaininlineaccess

object Use:
  def main(args: Array[String]): Unit =
    var reads = 0
    def cell(): Cell =
      reads += 1
      new Cell(7)
    println(Mid.read(cell()))
    println(reads)

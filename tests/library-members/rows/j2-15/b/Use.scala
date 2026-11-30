package genericclone

class Mixed extends CloneMethods
object Use:
  def two(m: Mixed): List[Int] = m.clone[Int, String](1)
  def one(m: Mixed): List[Int] = m.clone[Int]("one")

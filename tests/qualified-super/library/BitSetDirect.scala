trait Before extends scala.collection.SortedSet[Int] { override def diff(xs: scala.collection.Set[Int]): scala.collection.BitSet = scala.collection.immutable.BitSet(2).diff(xs) }
class C extends Before with scala.collection.BitSet {
 def bitSetFactory: scala.collection.SpecificIterableFactory[Int,scala.collection.BitSet] = scala.collection.BitSet
 def nwords: Int = 1
 def word(i: Int): Long = if (i == 0) 4L else 0L
 def fromBitMaskNoCopy(xs: Array[Long]): scala.collection.BitSet = scala.collection.immutable.BitSet.fromBitMaskNoCopy(xs)
}
object Main { def main(args: Array[String]): Unit = println(new C().concat(List(3)).size) }

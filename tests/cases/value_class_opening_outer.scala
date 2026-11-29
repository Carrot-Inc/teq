trait Family:
  def sample: Long

object Main:
  given values: Family with
    class Count(val n: Long) extends AnyVal:
      def read(x: Long = n): Long = x
    type Refined = Count { type Marker = Int }
    def read(v: Refined): Long = v.read()
    def sample: Long = read(new Count(6L).asInstanceOf[Refined])

  def main(args: Array[String]): Unit = println(values.sample)

package accessors.any

trait T {
  override def equals(that: Any): Boolean = super.equals(that)
  override def hashCode: Int = super.hashCode
  override def toString: String = "T>" + super.toString
}

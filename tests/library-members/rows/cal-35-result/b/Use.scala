package narrowgetter

object Use:
  def call(b: Base): String = b.entry[String]()
  def inherited(c: Child): String = c.entry[String]()

package literaldefault

object Use:
  def default(b: Base): Int = b.omitted
  def literal(b: Base): Int = b.literal("s")

package companionarguments

object Use:
  def own(c: () => Cell, s: String): Int = c().own(s)
  def peer(c: () => Cell, s: String): Int = c().peer(s)

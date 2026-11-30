package receiverowners

object Use:
  def same(c: () => Cell): Int = Published.own(c())
  def module(c: () => Cell): Int = Published.peer(c())

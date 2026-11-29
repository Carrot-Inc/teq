package erasurebottomglb

final class Ref

class Lib:
  def left[N <: Null, R <: Ref](x: N & R): Int = 1
  def right[N <: Null, R <: Ref](x: R & N): Int = 2

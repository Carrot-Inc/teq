package valueparamresult

final class Meter(val n: Int) extends AnyVal

object Api:
  def add(x: Meter): Meter = new Meter(x.n + 1)

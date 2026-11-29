package bridgeowner

trait G[T]:
  def get: T

class D extends G[String]:
  def get: String = "D"

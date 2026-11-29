package bridgeowner

object Use:
  def direct(d: D): String = d.get
  def via(g: G[String]): String = g.get
  def main(args: Array[String]): Unit = println((direct(new D), via(new D)))

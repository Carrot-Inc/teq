class Target:
  override def toString(): String = "Target.toString"
class Facade:
  val target = new Target
  export target.{toString as text}

@main def probe(): Unit = println(new Facade().text())

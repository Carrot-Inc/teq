package contextresultbridge

trait CT:
  @scala.annotation.targetName("ctx")
  def c: Int ?=> String

class CD extends CT:
  @scala.annotation.targetName("ctx")
  def c: Int ?=> String = summon[Int].toString

package longchain

object Main {
  private var number = 0
  private var events = List.empty[String]

  def e(label: String, v: Int): Int = {
    number += 1
    events = label :: events
    println(number.toString + ":" + label)
    v
  }

  def done(state: String): Unit = {
    var counts = ""
    var seen = List.empty[String]
    var remaining = events.reverse
    while remaining.nonEmpty do {
      val label = remaining.head
      if !seen.contains(label) then {
        if counts != "" then counts += ","
        counts += label + "=" + events.count(_ == label)
        seen = label :: seen
      }
      remaining = remaining.tail
    }
    println("counts: " + counts + "; state: " + state)
  }

  def main(args: Array[String]): Unit = {
    try Subject.exercise()
    catch case t: Throwable =>
      println("threw " + t.getClass.getName + ": " + t.getMessage + " after " + number)
    done(Subject.finalState)
  }
}

object Subject {
  import Main.e
  var n = 0
  class C { override def toString: String = { e("render", 0); n.toString } }
  def a(): C = { e("a", 0); new C }
  def b(): String = { e("b", 0); n = 1; "b" }

  def piece(): String = ""
  def exercise(): Unit = println("" + a() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + piece() + b())
  def finalState: String = n.toString
}

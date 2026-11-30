package structural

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
  class R extends Selectable {
    def applyDynamic(name: String)(args: Any*): Any =
      args(0).asInstanceOf[Int] + args(1).asInstanceOf[Int]
  }
  object K { val value = e("init", 2) }
  def exercise(): Unit = {
    val r = new R().asInstanceOf[R { def f(a: Int, b: Int): Int }]
    println(r.f(a = e("a", 1), b = K.value))
  }
  def finalState: String = "-"
}

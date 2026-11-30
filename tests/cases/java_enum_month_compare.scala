// The scala-library JavaScript platform lacks this java.time implementation.
// java.time.Month.compareTo returns the difference of ordinals.
object Main:
  def check(label: String, v: java.time.Month): Unit =
    println(label + " compareTo first\t" + (v.compareTo(java.time.Month.JANUARY)))
  def main(args: Array[String]): Unit =
    check("JANUARY", java.time.Month.JANUARY)
    check("FEBRUARY", java.time.Month.FEBRUARY)
    check("MARCH", java.time.Month.MARCH)
    check("APRIL", java.time.Month.APRIL)
    check("MAY", java.time.Month.MAY)
    check("JUNE", java.time.Month.JUNE)
    check("JULY", java.time.Month.JULY)
    check("AUGUST", java.time.Month.AUGUST)
    check("SEPTEMBER", java.time.Month.SEPTEMBER)
    check("OCTOBER", java.time.Month.OCTOBER)
    check("NOVEMBER", java.time.Month.NOVEMBER)
    check("DECEMBER", java.time.Month.DECEMBER)

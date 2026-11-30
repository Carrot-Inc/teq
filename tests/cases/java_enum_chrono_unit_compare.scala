// The scala-library JavaScript platform lacks this java.time implementation.
// java.time.temporal.ChronoUnit.compareTo returns the difference of ordinals.
object Main:
  def check(label: String, v: java.time.temporal.ChronoUnit): Unit =
    println(label + " compareTo first\t" + (v.compareTo(java.time.temporal.ChronoUnit.NANOS)))
  def main(args: Array[String]): Unit =
    check("NANOS", java.time.temporal.ChronoUnit.NANOS)
    check("MICROS", java.time.temporal.ChronoUnit.MICROS)
    check("MILLIS", java.time.temporal.ChronoUnit.MILLIS)
    check("SECONDS", java.time.temporal.ChronoUnit.SECONDS)
    check("MINUTES", java.time.temporal.ChronoUnit.MINUTES)
    check("HOURS", java.time.temporal.ChronoUnit.HOURS)
    check("HALF_DAYS", java.time.temporal.ChronoUnit.HALF_DAYS)
    check("DAYS", java.time.temporal.ChronoUnit.DAYS)
    check("WEEKS", java.time.temporal.ChronoUnit.WEEKS)
    check("MONTHS", java.time.temporal.ChronoUnit.MONTHS)
    check("YEARS", java.time.temporal.ChronoUnit.YEARS)
    check("DECADES", java.time.temporal.ChronoUnit.DECADES)
    check("CENTURIES", java.time.temporal.ChronoUnit.CENTURIES)
    check("MILLENNIA", java.time.temporal.ChronoUnit.MILLENNIA)
    check("ERAS", java.time.temporal.ChronoUnit.ERAS)
    check("FOREVER", java.time.temporal.ChronoUnit.FOREVER)

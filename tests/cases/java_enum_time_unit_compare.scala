// java.util.concurrent.TimeUnit.compareTo returns the difference of ordinals.
object Main:
  def check(label: String, v: java.util.concurrent.TimeUnit): Unit =
    println(label + " compareTo first\t" + (v.compareTo(java.util.concurrent.TimeUnit.NANOSECONDS)))
  def main(args: Array[String]): Unit =
    check("NANOSECONDS", java.util.concurrent.TimeUnit.NANOSECONDS)
    check("MICROSECONDS", java.util.concurrent.TimeUnit.MICROSECONDS)
    check("MILLISECONDS", java.util.concurrent.TimeUnit.MILLISECONDS)
    check("SECONDS", java.util.concurrent.TimeUnit.SECONDS)
    check("MINUTES", java.util.concurrent.TimeUnit.MINUTES)
    check("HOURS", java.util.concurrent.TimeUnit.HOURS)
    check("DAYS", java.util.concurrent.TimeUnit.DAYS)

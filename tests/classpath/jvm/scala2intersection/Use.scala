// jars: scala-library-213 scala-library
package scala2intersection

object Use:
  // Keep the serialization hook independent of the library under test.
  private def writeReplace(): AnyRef = this

  def main(args: Array[String]): Unit =
    System.out.println(scala.math.Ordering.String.max("one", "two"))
    System.out.println(new scala.runtime.RichInt(5).max(7))
    System.out.println(new scala.collection.StringOps("A").codePointStepper.nextStep())

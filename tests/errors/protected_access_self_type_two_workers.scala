// teq: --threads 2
// expect: 13:22: error: illegal access to protected method member in class C from trait Side
// expect: 1 error found
// At two workers the merge renumbers the accessor note's shape with the program, so the forward phase reads the
// note of the reference it was made for and refuses the access, as scalac does at any count.
package example
object Main:
  def run(): Unit =
    class C:
      protected[C] def member: Int = 7
    trait Side:
      self: C =>
      def get: Int = member
    ()
@main def start(): Unit =
  Main.run()
  println(7)

// teq: --target jvm
import java.io.*
trait V extends PrintStream:
  def shout(s: String): PrintStream = super.printf("%s!", s)
class E(o: OutputStream) extends PrintStream(o) with V
// expect: 5:7: error: Member method printf of mixin trait V is missing a concrete super implementation in class E.

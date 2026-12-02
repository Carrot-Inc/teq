object Main {
class Co[+A](val value: A)
def select[A <: String](x: Co[A]): Co[A] = x
val y = select(new Co("ok"))
summon[y.type <:< Co[String]]
val z: Co[CharSequence] = y
def main(args: Array[String]): Unit = println("ok")
}

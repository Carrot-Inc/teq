package p44
object Main:
  def f(x: Int): () => Int = () => x
  def main(args: Array[String]): Unit =
    val bytes = new java.io.ByteArrayOutputStream()
    val out = new java.io.ObjectOutputStream(bytes)
    out.writeObject(f(37))
    out.close()
    val in = new java.io.ObjectInputStream(new java.io.ByteArrayInputStream(bytes.toByteArray))
    println(in.readObject().asInstanceOf[() => Int]())

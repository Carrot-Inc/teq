//> using platform jvm
// split-watch: jvm
// Every JDK overload of a name the std Java layer lacks is callable.
@main def run(): Unit =
  println(Integer.getInteger("teq.absent", 5))
  println(java.lang.Long.getLong("teq.absent", 7L))
  println(Integer.parseUnsignedInt("ff", 0, 2, 16))
  println(Math.ulp(1.0f): Float)
  println(Character.toTitleCase(0x10428))
  println(java.util.Arrays.stream(Array(1, 2, 3)).sum())
  println(new java.lang.StringBuffer("banana").lastIndexOf("an", 2))
  println(java.nio.ByteBuffer.wrap(Array[Byte](0, 1, 0, 42)).getShort(2))

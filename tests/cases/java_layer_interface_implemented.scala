// std: scala-library
// teq: --std=scala-library
//> using platform js
// On JavaScript, a call through Readable to its absorbed read method reaches
// the implementation on the instantiated Reader.
// It pins JavaScript: the JVM watch's rebuild of this class is a row of its own (it asks for `override`).
class Reader extends java.lang.Readable { def read(buffer: java.nio.CharBuffer): Int = 37 }
@main def run(): Unit = { val r: java.lang.Readable = new Reader; println(r.read(null)) }

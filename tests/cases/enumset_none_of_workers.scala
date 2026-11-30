//> using platform jvm
// split-watch: jvm
// jars: scala-library
// teq: --threads 4
import java.util.concurrent.TimeUnit

@main def main(): Unit = println(java.util.EnumSet.noneOf(classOf[TimeUnit]).size)

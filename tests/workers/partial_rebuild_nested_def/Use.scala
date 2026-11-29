package rebuilt

def read: String = "" + Counter.take(Holder.inner.N) + Counter.held.k

@main def run(): Unit = println(read)

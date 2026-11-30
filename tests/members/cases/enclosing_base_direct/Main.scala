class Root { class Inner { def get: Root.this.type = Root.this } }
def read(r: Root)(x: r.Inner): r.type = x.get
@main def run(): Unit = println(1)

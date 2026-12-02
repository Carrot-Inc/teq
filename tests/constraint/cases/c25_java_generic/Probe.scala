object Main {
 val y = J.choose("a", "b")
 summon[y.type <:< String]
}

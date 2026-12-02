object Main {
 def pick[A, B >: String](x: A | B): List[A] = Nil
 val f = (s: String) => pick(s)
 summon[f.type <:< (String => List[Nothing])]
}

object Main {
 def f[A,B >: A,C >: B <: CharSequence](a:A,b:B,c:C): (A,B,C) = (a,b,c)
 val y = f("a","b","c")
 summon[y.type <:< (String,String,String)]
}

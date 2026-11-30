trait X { type A; type B = A }
trait Y { type B; type A = B }
def use(z: X & Y)(x: z.A): z.B = x

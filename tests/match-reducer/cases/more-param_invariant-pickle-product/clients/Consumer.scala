object Consumer { def f[A <: Probe.Inv[String]]: String = Probe.result[A] }

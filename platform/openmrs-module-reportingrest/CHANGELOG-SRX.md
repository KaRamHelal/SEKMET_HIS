# SRX change log

## 2.0.0.0.1 — 2026-10-01

- First SRX downstream revision: the OMOD tests use core's managed Mockito 3.12.4 instead of the Mockito 5 that the REST test JARs bring, which PowerMock 2.0.9 and byte-buddy 1.12 cannot run with. Consume the local Serialization XStream `0.3.0.0.6`.

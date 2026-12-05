# SRX change log

## 1.1.0.0.4-SNAPSHOT — 2026-10-01

- Tests also open `java.security` to static mocking.

## 1.1.0.0.3-SNAPSHOT — 2026-10-01

- Tests open `java.util.regex` and `java.net` to PowerMock/Mockito static mocking on Java 17.

## 1.1.0.0.2-SNAPSHOT — 2026-09-29

- PowerMock no longer redefines JDK XML packages in the API and OMOD tests (`java.xml` module access).

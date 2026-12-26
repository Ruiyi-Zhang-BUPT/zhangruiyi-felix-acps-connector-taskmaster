# Changelog

## 0.1.0 - 2026-12-26

- Initial ACPs-native connector (contract `acps-r-connector/v0.2`).
- Capabilities are declared in `acps-connector.json` and returned by `CONNECTOR.capabilities()`.
- Missing provider/dependency returns a fail-closed `ConnectorUnavailableError` (`CAPABILITY_UNAVAILABLE`); nothing is stubbed.

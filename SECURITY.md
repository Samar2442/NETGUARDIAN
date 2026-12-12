# Security Policy

## Reporting a Vulnerability
Please report security vulnerabilities privately to the repository maintainers rather than opening a public issue. Include steps to reproduce, affected components, and potential impact.

## Implemented Security Controls
- **Authentication & Sessions:** bcrypt (work factor 12), HS256 JWT (`iss`, `aud`, `exp`, `jti`), server-side `UserSession` revocation, and `RefreshToken` rotation with reuse detection.
- **Authorization:** Role-based access control (`viewer`, `network_engineer`, `admin`) enforced across all API routes and `/ws` WebSocket connections.
- **Remediation Safety:** Strict structured operation allowlisting (no arbitrary CLI/shell execution), `proposed_by != approved_by` separation of duties, SHA-256 canonical approval-to-execution digest binding, per-device execution locks, and `PRODUCTION` execution disabled by default.
- **Integrations:** Fernet-encrypted `CredentialVault`, mandatory SSH SHA-256 host-key pinning, SNMPv3 `authPriv` enforcement, approved private CIDR checks, and recursive secret redaction in logs and AI prompts.

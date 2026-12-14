# Identity and access

Date 2026-12-14. Owner Nexus Agronomics. Status, OIDC login implemented and tested against a local fake provider, customer provider validation outstanding.

## Two login paths

1. **Development password login.** Bounded and refused outside an explicit development or demonstration configuration. It exists for the synthetic demo and local work.
2. **OpenID Connect.** Authorization code with PKCE against the customer's identity provider. This is the path a real deployment uses.

## Configuration

| Variable | Meaning |
| --- | --- |
| `OIDC_ISSUER` | Provider issuer URL. Unset disables OIDC. |
| `OIDC_CLIENT_ID` | Registered client id. |
| `OIDC_CLIENT_SECRET` | Optional for a public client using PKCE, required for a confidential one. |
| `OIDC_REDIRECT_URI` | The API callback, `/api/v1/auth/oidc/callback`. |

Configuration fails at startup if an issuer is set without a client id and redirect URI.

## The flow

1. `GET /auth/oidc/login` performs discovery from `{issuer}/.well-known/openid-configuration`, generates a PKCE verifier and a nonce, and returns the provider authorization URL.
2. The browser goes to the provider, where the user authenticates and completes any MFA.
3. The provider redirects to `GET /auth/oidc/callback` with a code and state.
4. The API decrypts and validates the state, exchanges the code with the PKCE verifier, validates the ID token, maps the principal, and returns the ordinary MineAssure session token.

## Security properties

- **PKCE S256**, RFC 7636, so an intercepted authorization code is useless without the verifier.
- **Encrypted state**, a Fernet token derived from the application secret with a 10 minute TTL. The verifier and nonce are opaque to the browser, and tampering fails authenticated decryption.
- **Nonce binding**, the ID token nonce must equal the one in the state.
- **ID token validation**, signature against the provider JWKS with the matching `kid`, issuer, audience, expiry, issued-at, subject and nonce. No algorithm is accepted from the token beyond the JWK's declared one.
- **Principal mapping**, the verified email must belong to an existing active user with at least one membership. There is no auto-provisioning.
- **MFA belongs to the provider.** MineAssure never sees the second factor and must not claim to enforce it. A customer without MFA at the IdP has no MFA here.

## What is not covered

- SAML, SCIM provisioning and directory sync.
- Refresh tokens or token exchange. MineAssure issues its own eight hour HS256 session token after login, and the IdP is not consulted again during that session.
- Single logout and immediate IdP side revocation. Membership revocation is checked per request, the IdP session is not.
- Customer provider interoperability. The tests use a local fake provider with a real RSA key and real token validation, no network.

## Verification

The suite covers a successful login and callback, a tampered state, wrong nonce, wrong audience, expired token, wrong issuer, wrong signing key, unknown account, inactive account, configuration requirements and state opacity. See `apps/api/tests/test_oidc.py`.

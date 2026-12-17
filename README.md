<div align="center">

<img src="./assets/banner.svg">
<br><br>
<p align="center">
  <img src="https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white" height=30/>
  <img src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white" height=30/>
  <img src="https://img.shields.io/badge/Keycloak-OIDC-58A6FF?logo=keycloak&logoColor=white&labelColor=4D4D4D" height=30/>
  <img src="https://img.shields.io/badge/JWT-RS256-000000?logo=jsonwebtokens&logoColor=white" height=30/>
  <img src="https://img.shields.io/badge/Pydantic-E92063?logo=pydantic&logoColor=white" height=30/>
</p>

[Architecture](#-architecture) •
[Keycloak Setup](#-keycloak-setup) •
[Implementation](#-implementation) •
[Testing](#-testing-rbac) •
[Authorization Matrix](#-authorization-matrix) •
[Best Practices](#-production-best-practices)

</div>

---

<h2 style="color: #58A6FF">
  01 / Project Overview
</h2>

Modern microservices need authorization that enforces strict access boundaries **without cluttering business logic**. This project decouples identity from application code:

- **Keycloak** acts as the centralized OpenID Connect (OIDC) Identity Provider and issues RS256-signed JWTs.
- **FastAPI** verifies every token against Keycloak's JWKS endpoint and grants access based on claims inside it.
- **Roles** (`admin`, `auditor`, `user`) map to permissions, enforcing the principle of least privilege and simplifying compliance audits.

<h3 style="color: #79C0FF"> Highlights </h3>

| | |
|---|---|
| 🔑 **RS256 verification** | Public-key signature checks, no shared secrets in the API |
| ♻️ **Automatic key rotation** | `PyJWKClient` caches keys and picks up new ones without a restart |
| 🧩 **Composable role guards** | One reusable `has_role([...])` dependency protects any route |
| 🧱 **Typed identity model** | Pydantic `User` built from validated token claims |
| 🚦 **Clear failure modes** | `401` for invalid tokens, `403` for insufficient roles |

---

<h2 style="color: #00FF9C"> 02 / Architecture </h2>


```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant K as Keycloak (acme realm)
    participant A as FastAPI

    C->>K: Authenticate (username + password)
    K-->>C: Signed JWT (RS256)
    C->>A: GET /api/... with Authorization: Bearer <token>
    A->>K: Fetch JWKS (cached, rotates automatically)
    K-->>A: Public signing keys
    A->>A: Verify signature, iss, aud, exp
    A->>A: Check realm_access.roles
    alt Roles match
        A-->>C: 200 OK
    else Invalid token
        A-->>C: 401 Unauthorized
    else Missing role
        A-->>C: 403 Forbidden
    end
```

---
<h2>
    <span style="color: #C9A227">
        03 / Keycloak Setup
    </span>
</h2>

Configure Keycloak before writing any Python: create a realm, register the backend as a client, define roles, and assign them to users.

### 1. Register the client

Create a client in the **`acme`** realm using the **OpenID Connect** protocol with Client ID **`backend-api`**. This distinguishes the backend REST service from web or mobile clients.

<p align="center">
  <img src="assets/01-client-general.png" alt="General client configuration" width="800"><br>
  <em>Figure 1: General client configuration (OIDC, <code>backend-api</code>, <code>acme</code> realm)</em>
</p>

### 2. Enable capabilities and flows

| Setting | Purpose |
|---|---|
| **Client authentication** | Makes the client *confidential*, requiring a secret for server-to-server calls |
| **Standard flow** | Authorization Code Grant for interactive logins |
| **Direct access grants** | Resource Owner Password Credentials, used by Swagger UI and automated tests |

<p align="center">
  <img src="assets/02-client-capabilities.png" alt="Client capability settings" width="800"><br>
  <em>Figure 2: Client capability settings</em>
</p>

### 3. Lock down login URLs

| Field | Value |
|---|---|
| Root URL | `http://localhost:8080` |
| Valid Redirect URIs | `http://localhost:8080/*` |
| Web Origins | `*` |

Keycloak will only redirect and issue tokens to explicitly trusted origins.

> [!WARNING]
> `Web Origins: *` is convenient for local development. Restrict it to your real frontend origins in production.

<p align="center">
  <img src="assets/03-client-login-urls.png" alt="Login settings and access control URIs" width="800"><br>
  <em>Figure 3: Root URL, redirect URIs, and CORS web origins</em>
</p>

### 4. Define realm roles

| Role | Intended access |
|---|---|
| `admin` | Full system configuration |
| `auditor` | Read compliance reports |
| `user` | Standard dashboard |

Keycloak also ships built-in roles such as `offline_access` and `uma_authorization`.

<p align="center">
  <img src="assets/04-realm-roles.png" alt="Realm roles table" width="800"><br>
  <em>Figure 4: Realm roles (<code>admin</code>, <code>auditor</code>, <code>user</code>)</em>
</p>

### 5. Provision users

<p align="center">
  <img src="assets/05-users-directory.png" alt="Realm users directory" width="800"><br>
  <em>Figure 5: Users directory in the <code>acme</code> realm</em>
</p>

Create a user such as **`jmercer_x`** (John Mercer) with username, email, and first and last name.

<p align="center">
  <img src="assets/06-user-onboarding.png" alt="Onboarding a new user" width="800"><br>
  <em>Figure 6: Onboarding <code>jmercer_x</code></em>
</p>

### 6. Map roles to users

Assigned roles determine what Keycloak injects into the token's **`realm_access.roles`** array.

<p align="center">
  <img src="assets/07-user-role-mapping.png" alt="User role mapping" width="800"><br>
  <em>Figure 7: Assigning <code>admin</code> to <code>jmercer_x</code></em>
</p>

---
<h2 style="color: #58A6FF">
    04 / Implementation
</h2>

RBAC is enforced with FastAPI's dependency injection, **PyJWT** for cryptographic verification, and **Colorama** for colored terminal logging.

### Install

```bash
pip install "fastapi[standard]" "pyjwt[crypto]" colorama
```

Or save this as `requirements.txt`:

```text
fastapi[standard]
pyjwt[crypto]
colorama
```

### Configuration and JWKS client

```python
REALM = "acme"
ISSUER = f"http://localhost:8080/realms/{REALM}"
KEYCLOAK_TOKEN_URL = f"{ISSUER}/protocol/openid-connect/token"
KEYCLOAK_AUTH_URL = f"{ISSUER}/protocol/openid-connect/auth"
KEYCLOAK_CERT_URL = f"{ISSUER}/protocol/openid-connect/certs"

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=KEYCLOAK_TOKEN_URL)
jwks_client = PyJWKClient(KEYCLOAK_CERT_URL)
```

`PyJWKClient` handles public key caching and rotation. When Keycloak re-keys, FastAPI fetches the new keys with no restart.

### User model

```python
class User(BaseModel):
    ID: str
    name: str
    username: str
    email: str
    roles: list[str]
```

### `get_current_user`: validate the token

Extracts the Bearer token, verifies its RS256 signature against Keycloak's signing key, validates `iss`, `aud`, and `exp`, and builds a `User`.

```python
def get_current_user(token: str = Depends(oauth2_scheme)) -> User:
    try:
        signing_key = jwks_client.get_signing_key_from_jwt(token)
    except Exception as e:
        raise HTTPException(
            status_code=401,
            detail=f"Error getting signing key: {e}",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        decoded_token = decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            issuer=ISSUER,
            audience="account",
            options={"verify_exp": True, "verify_signature": True,
                     "require": ["exp", "iss", "aud"]},
        )
    except Exception:
        raise HTTPException(
            status_code=401,
            detail="Unknown User",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return User(
        ID=decoded_token.get("sub"),
        name=decoded_token.get("name"),
        username=decoded_token.get("preferred_username"),
        email=decoded_token.get("email"),
        roles=decoded_token.get("realm_access").get("roles"),
    )
```

**Security highlights**

- Only **RS256** is accepted.
- Issuer (`ISSUER`) and audience (`"account"`) are asserted.
- Roles come straight from `realm_access.roles`.
- Any cryptographic failure or tampering returns **`401 Unauthorized`**.

### `has_role`: reusable role guard

A dependency factory that takes the allowed roles and returns a FastAPI dependency.

```python
def has_role(required_roles: list[str]):
    def role_checker(user: User = Depends(get_current_user)) -> User:
        if not set(user.roles) & set(required_roles):
            raise HTTPException(
                status_code=403,
                detail=f"Access denied. Required roles: {required_roles}, User roles: {user.roles}",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return user
    return role_checker
```

A set intersection gives fast matching. If the user holds none of the required roles, the API returns **`403 Forbidden`** and lists required vs. assigned roles.

### Protecting endpoints

Apply guards as a **parameter dependency** (when you need the `User`) or in the route's **`dependencies`** list (when you only need the check).

```python
# 🌍 Public
@app.get("/")
def read_root():
    return {"message": "Hello, World!"}

@app.get("/api/current/time")
def get_current_time():
    return {
        "Date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "timestamp": datetime.now().timestamp(),
    }

# 🛡 Admin only (parameter dependency)
@app.get("/api/admin/console")
def configure_system(client_info: User = Depends(has_role(["admin"]))):
    return {
        "message": f"{client_info.username} has accessed the system configuration endpoint.",
        "client_info": client_info,
    }

# Auditor or admin (decorator dependency)
@app.get("/api/compliance/reports",
         dependencies=[Depends(has_role(["auditor", "admin"]))])
def get_compliance_reports():
    return {
        "message": "Access granted to compliance reports endpoint.",
        "report": {
            "report_id": "REP-8821",
            "report_name": "Fake/Dummy Quarterly Compliance Report",
            "status": "Compliant",
            "metrics": {"pii_scrubbed": True, "encryption_active": True},
        },
    }

# Any internal role
@app.get("/api/dashboard",
         dependencies=[Depends(has_role(["user", "auditor", "admin"]))])
def get_dashboard():
    return {"message": "Access granted to dashboard endpoint."}

# Any authenticated user
@app.get("/api/current_user")
def get_who_am_i(client_info: User = Depends(get_current_user)):
    return {
        "message": "Access granted to current user endpoint.",
        "Current User Info": client_info,
    }
```

---

<h2 style="color: #FF4D6D">
    05 / Testing RBAC
</h2>

Run the app and open Swagger UI at **`http://localhost:8000/docs`**.

```bash
fastapi dev main.py
```

### 1. Authenticate

Click **Authorize** and sign in with Keycloak credentials. This fetches an access token through the Resource Owner Password Credentials grant.

<p align="center">
  <img src="assets/08-swagger-authorize.png" alt="Swagger UI OAuth2 modal" width="800"><br>
  <em>Figure 8: Swagger UI OAuth2 authentication</em>
</p>

### 2. Identity check: `200 OK`

`GET /api/current_user` with a valid token returns the user's username, email, and roles.

<p align="center">
  <img src="assets/09-current-user-200.png" alt="Current user request returning 200" width="800"><br>
  <em>Figure 9: <code>/api/current_user</code> returns decoded claims</em>
</p>

### 3. Authorized admin: `200 OK`

`jmercer_x` holds the `admin` role, so `/api/admin/console` grants access.

<p align="center">
  <img src="assets/10-admin-console-200.png" alt="Admin console request returning 200" width="800"><br>
  <em>Figure 10: Admin endpoint with the <code>admin</code> role</em>
</p>

### 4. Role mismatch: `403 Forbidden`

An authenticated user without `admin` is blocked, and the response spells out required vs. assigned roles.

<p align="center">
  <img src="assets/11-admin-console-403.png" alt="Admin console request returning 403" width="800"><br>
  <em>Figure 11: Access denied due to role mismatch</em>
</p>

---

<h2 style="color: #0F766E">
    06 / Authorization Matrix
</h2>

| Endpoint | Method | Allowed Roles | Guard | Unauthorized | Forbidden |
|---|:---:|---|---|:---:|:---:|
| `/` | GET | Public | None | n/a | n/a |
| `/api/current/time` | GET | Public | None | n/a | n/a |
| `/api/current_user` | GET | Any authenticated | Bearer token | `401` | n/a |
| `/api/admin/console` | GET | `admin` | `has_role(['admin'])` | `401` | `403` |
| `/api/compliance/reports` | GET | `auditor`, `admin` | `has_role(['auditor', 'admin'])` | `401` | `403` |
| `/api/dashboard` | GET | `user`, `auditor`, `admin` | `has_role(['user', 'auditor', 'admin'])` | `401` | `403` |

---

<h2 style="color: #00FF9C">
    07 / Production Best Practices
</h2>

- **Short-lived access tokens and refresh rotation.** Use 5 to 15 minute lifespans with refresh tokens to shrink the window if a token is intercepted.
- **Strict audience and issuer validation.** Always verify `iss` and `aud`. Skipping audience checks lets tokens issued for other services be replayed against your API.
- **Least privilege with scoped client roles.** Realm roles are global; client roles are scoped to `backend-api`. Prefer client roles for application-specific permissions.
- **Secrets in the environment.** Never hardcode realm URLs, client secrets, or credentials. Load them with Pydantic `BaseSettings` or environment variables.
- **TLS everywhere.** Run Keycloak and FastAPI behind HTTPS to prevent Bearer token sniffing.
- **Don't log tokens.** Raw tokens and decoded claims are credentials. Avoid printing them outside local debugging.

---

## Author
**Rao Ahmed Bin Aleem** 

[![LinkedIn](https://img.shields.io/badge/LinkedIn-linkedin.com/in/rao--ahmed--bin--aleem/-0A66C2?style=for-the-badge&labelColor=0A66C2&logo=data:image/svg+xml;base64,PHN2ZyB3aWR0aD0nMjU2JyBoZWlnaHQ9JzI1NicgeG1sbnM9J2h0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnJyBwcmVzZXJ2ZUFzcGVjdFJhdGlvPSd4TWlkWU1pZCcgdmlld0JveD0nMCAwIDI1NiAyNTYnPjxwYXRoIGQ9J00yMTguMTIzIDIxOC4xMjdoLTM3LjkzMXYtNTkuNDAzYzAtMTQuMTY1LS4yNTMtMzIuNC0xOS43MjgtMzIuNC0xOS43NTYgMC0yMi43NzkgMTUuNDM0LTIyLjc3OSAzMS4zNjl2NjAuNDNoLTM3LjkzVjk1Ljk2N2gzNi40MTN2MTYuNjk0aC41MWEzOS45MDcgMzkuOTA3IDAgMCAxIDM1LjkyOC0xOS43MzNjMzguNDQ1IDAgNDUuNTMzIDI1LjI4OCA0NS41MzMgNTguMTg2bC0uMDE2IDY3LjAxM1pNNTYuOTU1IDc5LjI3Yy0xMi4xNTcuMDAyLTIyLjAxNC05Ljg1Mi0yMi4wMTYtMjIuMDA5LS4wMDItMTIuMTU3IDkuODUxLTIyLjAxNCAyMi4wMDgtMjIuMDE2IDEyLjE1Ny0uMDAzIDIyLjAxNCA5Ljg1MSAyMi4wMTYgMjIuMDA4QTIyLjAxMyAyMi4wMTMgMCAwIDEgNTYuOTU1IDc5LjI3bTE4Ljk2NiAxMzguODU4SDM3Ljk1Vjk1Ljk2N2gzNy45N3YxMjIuMTZaTTIzNy4wMzMuMDE4SDE4Ljg5QzguNTgtLjA5OC4xMjUgOC4xNjEtLjAwMSAxOC40NzF2MjE5LjA1M2MuMTIyIDEwLjMxNSA4LjU3NiAxOC41ODIgMTguODkgMTguNDc0aDIxOC4xNDRjMTAuMzM2LjEyOCAxOC44MjMtOC4xMzkgMTguOTY2LTE4LjQ3NFYxOC40NTRjLS4xNDctMTAuMzMtOC42MzUtMTguNTg4LTE4Ljk2Ni0xOC40NTMnIGZpbGw9JyNmZmYnLz48L3N2Zz4K&logoColor=white)](https://www.linkedin.com/in/rao-ahmed-bin-aleem/)

[![Medium](https://img.shields.io/badge/Medium-medium.com/@raoopf-000000?style=for-the-badge&logo=medium&logoColor=white&labelColor=000000)](https://medium.com/@raoopf)

[![Gmail](https://img.shields.io/badge/Gmail-raoopf@gmail.com-EA4335?style=for-the-badge&logo=gmail&logoColor=white&labelColor=EA4335)](mailto:raoopf@gmail.com)

---
<div align="center">

Built with **FastAPI** + **Keycloak** · Authorization you can audit.

</div>


from datetime import datetime
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel
from jwt import PyJWKClient, decode
from colorama import Fore, init

# Initialize colorama and automatically reset colors back to default after each print
init(autoreset=True)

# Keycloak configuration
REALM = "acme"
ISSUER = f"http://localhost:8080/realms/{REALM}"
KEYCLOAK_TOKEN_URL = f"http://localhost:8080/realms/{REALM}/protocol/openid-connect/token"
KEYCLOAK_AUTH_URL = f"http://localhost:8080/realms/{REALM}/protocol/openid-connect/auth"
KEYCLOAK_CERT_URL = f"http://localhost:8080/realms/{REALM}/protocol/openid-connect/certs"


oauth2_scheme = OAuth2PasswordBearer(tokenUrl=KEYCLOAK_TOKEN_URL)
# oauth2_scheme = OAuth2AuthorizationCodeBearer(authorizationUrl=KEYCLOAK_AUTH_URL, tokenUrl=KEYCLOAK_TOKEN_URL, refreshUrl=KEYCLOAK_TOKEN_URL)

jwks_client = PyJWKClient(KEYCLOAK_CERT_URL)

class User(BaseModel):
    ID: str
    name: str
    username:str
    email: str
    roles: list[str]

# Verify the token and extract claims
def get_current_user(token:str = Depends(oauth2_scheme)) -> User:
    print(Fore.GREEN + f"\nToken received:", token)
    
    try:
        signing_key = jwks_client.get_signing_key_from_jwt(token)
        print(Fore.BLUE + "\nSigning key:", signing_key._jwk_data)

    except Exception as e:
        print(Fore.RED + "Error Getting Signing Key:", str(e))
        raise HTTPException(
            status_code=401,
            detail=f"Error getting signing key: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        decoded_token = decode(
            token, 
            signing_key.key, 
            algorithms=["RS256"], 
            issuer=ISSUER, 
            audience="account", 
            verify=True, 
            options={"verify_exp": True, "verify_signature": True, "require": ["exp", "iss", "aud"]})
        print(Fore.YELLOW + "\nDecoded token:", decoded_token)
    
    except Exception as e:
        print(Fore.RED + f"\n[Invalid token Error]: {str(e)}")
        raise HTTPException(
            status_code=401,
            detail="Unknown User",
            headers={"WWW-Authenticate": "Bearer"},
        )

    client_info = User(
        ID=decoded_token.get("sub"),
        name=decoded_token.get("name"),
        username=decoded_token.get("preferred_username"),
        email=decoded_token.get("email"),
        roles=decoded_token.get("realm_access").get("roles")
    )

    return client_info

# 1. Redefine has_role to return a dependency function
def has_role(required_roles: list[str]):
    # This inner function is what FastAPI will actually execute
    def role_checker(user: User = Depends(get_current_user)) -> User:
        print(Fore.CYAN + f"\nChecking roles for user: {user.username}, Required roles: {required_roles}, User roles: {user.roles}")
        
        # Turn lists into sets to use .intersection()
        user_roles_set = set(user.roles)
        required_roles_set = set(required_roles)

        if not user_roles_set.intersection(required_roles_set):
            raise HTTPException(
                status_code=403,
                detail=f"Access denied. Required roles: {required_roles}, User roles: {user.roles}",
                headers={"WWW-Authenticate": "Bearer"},
            )
        
        return user
    return role_checker


''' Initialize the application '''
app = FastAPI()

'''
These are the public endpoints that do not require authentication or authorization. They are accessible to anyone without a valid token. The root endpoint ("/") returns a simple greeting message, while the "/api/current/time" endpoint returns the current date and timestamp. These endpoints can be used for testing or as public information endpoints.
'''
# Define a root GET endpoint
@app.get("/")
def read_root():
    return {"message": "Hello, World!"}

# Define a GET endpoint to return the current date and timestamp
@app.get("/api/current/time")
def get_current_time():
    return{
        "Date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "timestamp": datetime.now().timestamp()
    }

'''
These are the protected endpoints that require authentication and authorization. They are accessible only to users with valid tokens and the appropriate roles. The `has_role` function is used to enforce role-based access control (RBAC) for these endpoints. Depending on the method used, the `has_role` function can be applied as a dependency in the route decorator or as a parameter in the route function itself. If a user does not have the required roles, an HTTPException is raised, denying access to the endpoint.
'''

# Method 1: Using `has_role` as a parameter in the route function
@app.get("/api/admin/console")
def configure_system(client_info: User = Depends(has_role(["admin"]))):
    return {
        "message": f"{client_info.username} has accessed the system configuration endpoint.",
        "client_info": client_info
    }

# Method 2: Using `has_role` as a dependency in the route decorator
@app.get("/api/compliance/reports", dependencies=[Depends(has_role(["auditor", "admin"]))])
def get_compliance_reports():
    return {
        "message": "Access granted to compliance reports endpoint.",
        "report":{
            "report_id": "REP-8821",
            "report_name": "Fake/Dummy Quarterly Compliance Report",
            "status": "Compliant",
            "metrics": {"pii_scrubbed": True, "encryption_active": True}
        }
    }

@app.get("/api/dashboard", dependencies=[Depends(has_role(["user", "auditor", "admin"]))])
def get_dashboard():
    return {
        "message": "Access granted to dashboard endpoint."
    }


@app.get("/api/current_user")
def get_who_am_i(client_info: User = Depends(get_current_user)):
    return {
        "message": "Access granted to current user endpoint.",
        "Current User Info": client_info
    }
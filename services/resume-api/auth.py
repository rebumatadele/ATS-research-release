"""
Authentication and Authorization System
"""
from datetime import datetime, timedelta
from typing import Optional
from jose import JWTError, jwt
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from neo4j import GraphDatabase
import os

# JWT Configuration
SECRET_KEY = os.getenv("JWT_SECRET_KEY", "your-secret-key-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24  # 24 hours

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer()

# Neo4j connection
NEO4J_URL = os.getenv("NEO4J_URL", "bolt://neo4j:7687")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "change-this-password")


def get_db_driver():
    """Get Neo4j driver"""
    return GraphDatabase.driver(NEO4J_URL, auth=("neo4j", NEO4J_PASSWORD))


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify password"""
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """Hash password"""
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    """Create JWT token"""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Get current authenticated user"""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    try:
        token = credentials.credentials
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    
    # Get user from Neo4j
    driver = get_db_driver()
    with driver.session() as session:
        result = session.run("""
            MATCH (u:User {email: $email})
            RETURN u.email as email, u.name as name, u.role as role, u.status as status
        """, email=email)
        record = result.single()
        if not record or record["status"] != "active":
            raise credentials_exception
        
        return {
            "email": record["email"],
            "name": record["name"],
            "role": record["role"]
        }


def require_admin(current_user: dict = Depends(get_current_user)):
    """Require admin role"""
    if current_user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    return current_user


def create_user(email: str, password: str, name: str, role: str = "user"):
    """Create new user in Neo4j"""
    driver = get_db_driver()
    with driver.session() as session:
        # Check if user exists
        result = session.run("MATCH (u:User {email: $email}) RETURN u", email=email)
        if result.single():
            raise ValueError("User already exists")
        
        # Create user
        hashed_password = get_password_hash(password)
        session.run("""
            CREATE (u:User {
                email: $email,
                name: $name,
                password: $password,
                role: $role,
                status: 'active',
                createdAt: datetime()
            })
        """, email=email, name=name, password=hashed_password, role=role)
    
    driver.close()


def authenticate_user(email: str, password: str) -> Optional[dict]:
    """Authenticate user"""
    driver = get_db_driver()
    with driver.session() as session:
        result = session.run("""
            MATCH (u:User {email: $email})
            RETURN u.email as email, u.password as password, u.name as name, 
                   u.role as role, u.status as status
        """, email=email)
        record = result.single()
        
        if not record:
            return None
        
        if record["status"] != "active":
            return None
        
        if not verify_password(password, record["password"]):
            return None
        
        return {
            "email": record["email"],
            "name": record["name"],
            "role": record["role"]
        }

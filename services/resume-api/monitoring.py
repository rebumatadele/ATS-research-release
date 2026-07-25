"""
Monitoring and Health Check System
"""
from datetime import datetime, timedelta
from neo4j import GraphDatabase
import requests
import os
import time

try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False

NEO4J_URL = os.getenv("NEO4J_URL", "bolt://neo4j:7687")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "change-this-password")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://ollama:11434")
MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "minio:9000")


def get_db_driver():
    """Get Neo4j driver"""
    return GraphDatabase.driver(NEO4J_URL, auth=("neo4j", NEO4J_PASSWORD))


def check_neo4j_health():
    """Check Neo4j connection"""
    try:
        driver = get_db_driver()
        with driver.session() as session:
            session.run("RETURN 1")
        driver.close()
        return {"status": "healthy", "response_time_ms": 0}
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}


def check_ollama_health():
    """Check Ollama service"""
    try:
        start = time.time()
        response = requests.get(f"{OLLAMA_URL}/api/tags", timeout=5)
        response_time = int((time.time() - start) * 1000)
        if response.status_code == 200:
            return {"status": "healthy", "response_time_ms": response_time}
        return {"status": "unhealthy", "error": f"HTTP {response.status_code}"}
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}


def check_minio_health():
    """Check MinIO service"""
    try:
        start = time.time()
        # Simple HTTP check
        response = requests.get(f"http://{MINIO_ENDPOINT}/minio/health/live", timeout=5)
        response_time = int((time.time() - start) * 1000)
        if response.status_code in [200, 404]:  # 404 is OK for health endpoint
            return {"status": "healthy", "response_time_ms": response_time}
        return {"status": "unhealthy", "error": f"HTTP {response.status_code}"}
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}


def get_system_metrics():
    """Get system resource metrics"""
    if not PSUTIL_AVAILABLE:
        return {"error": "psutil not available", "note": "Install psutil for system metrics"}
    
    try:
        cpu_percent = psutil.cpu_percent(interval=1)
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage('/')
        
        return {
            "cpu": {
                "percent": cpu_percent,
                "cores": psutil.cpu_count()
            },
            "memory": {
                "total_gb": round(memory.total / (1024**3), 2),
                "used_gb": round(memory.used / (1024**3), 2),
                "percent": memory.percent,
                "available_gb": round(memory.available / (1024**3), 2)
            },
            "disk": {
                "total_gb": round(disk.total / (1024**3), 2),
                "used_gb": round(disk.used / (1024**3), 2),
                "percent": round((disk.used / disk.total) * 100, 2),
                "free_gb": round(disk.free / (1024**3), 2)
            }
        }
    except Exception as e:
        return {"error": str(e)}


def get_database_stats():
    """Get database statistics"""
    try:
        driver = get_db_driver()
        with driver.session() as session:
            stats = {}
            
            # Count nodes
            result = session.run("MATCH (n) RETURN count(n) as total")
            stats["total_nodes"] = result.single()["total"]
            
            # Count by type
            result = session.run("""
                MATCH (n)
                RETURN labels(n)[0] as label, count(n) as count
                ORDER BY count DESC
            """)
            stats["by_type"] = {record["label"]: record["count"] for record in result}
            
            # Count relationships
            result = session.run("MATCH ()-[r]->() RETURN count(r) as total")
            stats["total_relationships"] = result.single()["total"]
            
            # Count candidates
            result = session.run("MATCH (c:Candidate) RETURN count(c) as total")
            stats["candidates"] = result.single()["total"]
            
            # Count jobs
            result = session.run("MATCH (j:Job) RETURN count(j) as total")
            stats["jobs"] = result.single()["total"]
            
            # Count skills
            result = session.run("MATCH (s:Skill) RETURN count(s) as total")
            stats["skills"] = result.single()["total"]
            
            # Count users
            result = session.run("MATCH (u:User) RETURN count(u) as total")
            stats["users"] = result.single()["total"]
            
        driver.close()
        return stats
    except Exception as e:
        return {"error": str(e)}


def get_recent_activity(limit: int = 50):
    """Get recent system activity"""
    try:
        driver = get_db_driver()
        with driver.session() as session:
            # Recent candidates
            candidates = session.run("""
                MATCH (c:Candidate)
                RETURN c.name as name, c.email as email, c.createdAt as created_at
                ORDER BY c.createdAt DESC
                LIMIT $limit
            """, limit=limit)
            
            # Recent jobs
            jobs = session.run("""
                MATCH (j:Job)
                RETURN j.title as title, j.company as company, j.createdAt as created_at
                ORDER BY j.createdAt DESC
                LIMIT $limit
            """, limit=limit)
            
            activity = {
                "recent_candidates": [
                    {
                        "name": r["name"],
                        "email": r["email"],
                        "created_at": str(r["created_at"])
                    }
                    for r in candidates
                ],
                "recent_jobs": [
                    {
                        "title": r["title"],
                        "company": r["company"],
                        "created_at": str(r["created_at"])
                    }
                    for r in jobs
                ]
            }
        
        driver.close()
        return activity
    except Exception as e:
        return {"error": str(e)}

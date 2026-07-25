"""
Resume Upload API - Direct processing
"""
from fastapi import FastAPI, File, UploadFile, Form, HTTPException, BackgroundTasks, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr
from typing import Optional, List
import os
import io
import json
import requests
from datetime import datetime, timedelta
from minio import Minio
from minio.error import S3Error
from neo4j import GraphDatabase
import uuid
import logging
import sys
import re
from zpdf_wrapper import extract_text_from_pdf
from auth import (
    create_user, authenticate_user, get_current_user, require_admin,
    create_access_token, get_password_hash, get_db_driver
)
from monitoring import (
    check_neo4j_health, check_ollama_health, check_minio_health,
    get_system_metrics, get_database_stats, get_recent_activity
)
from analytics import (
    get_dashboard_stats, get_skill_analytics, get_job_analytics, get_user_activity
)

# Setup logging to stdout
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

app = FastAPI(title="Resume Upload API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configuration
MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "minio:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "minioadmin")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "minioadmin")
NEO4J_URL = os.getenv("NEO4J_URL", "bolt://neo4j:7687")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "change-this-password")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://ollama:11434")
BUCKET_NAME = "resumes"

# Initialize MinIO client
minio_client = Minio(
    MINIO_ENDPOINT,
    access_key=MINIO_ACCESS_KEY,
    secret_key=MINIO_SECRET_KEY,
    secure=False
)

# Ensure bucket exists
try:
    if not minio_client.bucket_exists(BUCKET_NAME):
        minio_client.make_bucket(BUCKET_NAME)
except S3Error as e:
    print(f"MinIO setup error: {e}")


@app.post("/upload/resume")
async def upload_resume(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    candidate_email: str = Form(...),
    candidate_name: str = Form(...)
):
    """
    Upload a resume and process it directly
    """
    
    # Validate file type
    if not file.filename.endswith('.pdf'):
        raise HTTPException(400, "Only PDF files are supported")
    
    # Generate unique filename
    file_id = str(uuid.uuid4())
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    object_name = f"{timestamp}_{file_id}_{file.filename}"
    
    try:
        # Read PDF content
        content = await file.read()
        
        # Upload to MinIO
        minio_client.put_object(
            BUCKET_NAME,
            object_name,
            data=io.BytesIO(content),
            length=len(content),
            content_type="application/pdf"
        )
        
        # Process in background
        background_tasks.add_task(
            process_resume,
            pdf_content=content,
            candidate_id=file_id,
            candidate_email=candidate_email,
            candidate_name=candidate_name
        )
        
        return {
            "success": True,
            "candidate_id": file_id,
            "object_name": object_name,
            "message": "Resume uploaded and processing started"
        }
        
    except S3Error as e:
        raise HTTPException(500, f"MinIO error: {str(e)}")
    except Exception as e:
        raise HTTPException(500, f"Processing error: {str(e)}")


@app.post("/upload/job")
async def upload_job(
    background_tasks: BackgroundTasks,
    title: str = Form(...),
    description: str = Form(...),
    requirements: str = Form(...),
    company: str = Form(...)
):
    """
    Post a job and process it
    """
    
    job_id = str(uuid.uuid4())
    
    try:
        # Process in background
        background_tasks.add_task(
            process_job,
            job_id=job_id,
            title=title,
            description=description,
            requirements=requirements,
            company=company
        )
        
        return {
            "success": True,
            "job_id": job_id,
            "message": "Job posted and processing started"
        }
        
    except Exception as e:
        raise HTTPException(500, f"Processing error: {str(e)}")


@app.post("/match/job/{job_id}")
async def match_candidates_to_job(job_id: str, background_tasks: BackgroundTasks):
    """
    Trigger matching for a job
    """
    
    try:
        background_tasks.add_task(run_matching, job_id)
        
        return {
            "success": True,
            "message": "Matching started"
        }
        
    except Exception as e:
        raise HTTPException(500, f"Matching error: {str(e)}")


def process_resume(pdf_content: bytes, candidate_id: str, candidate_email: str, candidate_name: str):
    """Process resume: extract text, get entities, store in Neo4j"""
    try:
        logger.info(f"PROCESS: Starting resume processing for {candidate_name} ({candidate_id})")
        
        # Extract text from PDF
        text = extract_text_from_pdf(pdf_content)
        logger.info(f"PROCESS: PDF text extracted: {len(text)} characters")
        if len(text) < 50:
            logger.warning(f"PROCESS: Very short text extracted, PDF might be image-based")
        
        # Extract entities via LLM
        entities = extract_entities_with_llm(text)
        logger.info(f"PROCESS: Entities extracted: {entities}")
        
        # Store in Neo4j
        store_candidate_in_neo4j(candidate_id, candidate_email, candidate_name, entities)
        logger.info(f"PROCESS: Candidate stored in Neo4j with {len(entities.get('skills', []))} skills")
        
    except Exception as e:
        logger.error(f"PROCESS: Error processing resume {candidate_id}: {e}", exc_info=True)


def process_job(job_id: str, title: str, description: str, requirements: str, company: str):
    """Process job: extract requirements, store in Neo4j"""
    try:
        # Extract requirements via LLM
        job_data = extract_job_requirements(title, description, requirements)
        
        # Store in Neo4j
        store_job_in_neo4j(job_id, title, company, job_data)
        
    except Exception as e:
        print(f"Error processing job {job_id}: {e}")


def run_matching(job_id: str):
    """Run candidate matching for a job with XAI explanations"""
    try:
        driver = GraphDatabase.driver(NEO4J_URL, auth=("neo4j", NEO4J_PASSWORD))
        
        with driver.session() as session:
            # Get job details
            job_result = session.run("""
                MATCH (j:Job {id: $job_id})
                OPTIONAL MATCH (j)-[:REQUIRES_SKILL]->(s:Skill)
                WITH j, collect(s.name) as required_skills
                RETURN j.title as title, required_skills
            """, job_id=job_id)
            
            job_record = job_result.single()
            if not job_record:
                logger.error(f"Job {job_id} not found for matching")
                return
            
            job_title = job_record["title"]
            required_skills = job_record["required_skills"]
            
            # Get all candidates with their skills
            candidates_result = session.run("""
                MATCH (c:Candidate)
                OPTIONAL MATCH (c)-[:HAS_SKILL]->(s:Skill)
                WITH c, collect(s.name) as all_skills
                RETURN c.id as id, c.name as name, c.experienceYears as exp_years, all_skills
            """)
            
            # Match each candidate and store with explanation
            for record in candidates_result:
                candidate_id = record["id"]
                candidate_name = record["name"]
                all_skills = record["all_skills"] or []
                experience_years = record["exp_years"] or 0
                
                # Calculate matching
                matching_skills = [s for s in all_skills if s in required_skills]
                match_count = len(matching_skills)
                total_required = len(required_skills)
                score = (match_count / total_required * 100) if total_required > 0 else 0
                
                # Only create relationship if score > 30%
                if score >= 30:
                    # Generate XAI explanation
                    explanation = generate_explanation(
                        candidate_name=candidate_name,
                        score=score,
                        matching_skills=matching_skills,
                        all_skills=all_skills,
                        required_skills=required_skills,
                        experience_years=experience_years,
                        job_title=job_title
                    )
                    
                    # Store relationship with explanation (using MATCHED_FOR for consistency)
                    session.run("""
                        MATCH (c:Candidate {id: $candidate_id})
                        MATCH (j:Job {id: $job_id})
                        MERGE (c)-[m:MATCHED_FOR]->(j)
                        SET m.score = $score,
                            m.explanation = $explanation,
                            m.matching_skills = $match_count,
                            m.total_required = $total_required,
                            m.created_at = datetime()
                    """, candidate_id=candidate_id, job_id=job_id, 
                        score=score, explanation=explanation,
                        match_count=match_count, total_required=total_required)
        
        driver.close()
        logger.info(f"Matching completed for job {job_id}")
        
    except Exception as e:
        logger.error(f"Error matching job {job_id}: {e}", exc_info=True)


# PDF extraction moved to zpdf_wrapper.py for better performance


def extract_entities_with_llm(text: str) -> dict:
    """Extract entities from resume using Ollama template"""
    # Limit text for speed, but allow more for the 2B model to have context
    text = text[:6000] if len(text) > 6000 else text
    
    logger.info(f"LLM: Extracting from text ({len(text)} chars)...")
    
    try:
        logger.info(f"LLM: Calling Ollama at {OLLAMA_URL}")
        # We rely on the Modelfile's SYSTEM prompt to enforce JSON. 
        # Passing just the text as user message.
        response = requests.post(
            f"{OLLAMA_URL}/api/generate",
            json={
                "model": "ats-parser",
                "prompt": text,
                "stream": False,
                "options": {
                    "temperature": 0.0, # Double ensure deterministic output
                    "num_ctx": 8192
                }
            },
            timeout=120
        )
        result = response.json()
        llm_response = result.get("response", "{}")
        logger.info(f"LLM: Raw response (first 200 chars): {llm_response[:200]}...")
        
        # Robust JSON extraction
        entities = None
        cleaned = llm_response.strip()
        
        # 1. Try direct parsing
        try:
            entities = json.loads(cleaned)
        except json.JSONDecodeError:
            # 2. Try to find the JSON block if wrapped in text/markdown
            try:
                # Find the first { and last }
                start = cleaned.find('{')
                end = cleaned.rfind('}') + 1
                if start != -1 and end > start:
                    json_str = cleaned[start:end]
                    entities = json.loads(json_str)
            except Exception as e:
                logger.error(f"LLM: Failed to clean/parse JSON: {e}")

        if not entities:
            logger.warning("LLM: Could not parse JSON. Returning empty structure.")
            return {"skills": [], "experience_years": 0, "companies": [], "education_level": None}

        # Normalize extraction
        normalized = {
            "name": entities.get("name"),
            "email": entities.get("email"),
            "skills": [],
            "experience_years": 0,
            "companies": entities.get("companies", []),
            "education_level": entities.get("education_level")
        }

        # Handle Skills (array of strings)
        raw_skills = entities.get("skills", [])
        if isinstance(raw_skills, list):
            normalized["skills"] = [str(s).lower().strip() for s in raw_skills if isinstance(s, str)]
        
        # Handle Experience (integer)
        try:
            exp = entities.get("experience_years", 0)
            normalized["experience_years"] = int(exp) if exp is not None else 0
        except:
            normalized["experience_years"] = 0

        logger.info(f"LLM: Extracted {len(normalized['skills'])} skills, {normalized['experience_years']} years exp.")
        return normalized

    except Exception as e:
        logger.error(f"LLM: Critical Error: {e}", exc_info=True)
        return {"skills": [], "experience_years": 0, "companies": [], "education_level": None}


def extract_job_requirements(title: str, description: str, requirements: str) -> dict:
    """Extract job requirements using Ollama"""
    text = f"{title}\n\n{description}\n\n{requirements}"[:4000]
    
    prompt = f"""Extract required skills from this job posting in JSON format:
{{
  "required_skills": ["skill1", "skill2"],
  "experience_years": 5,
  "education_level": "Bachelor's",
  "key_responsibilities": ["resp1", "resp2"]
}}

Job Posting:
{text}

Return only valid JSON."""
    
    try:
        response = requests.post(
            f"{OLLAMA_URL}/api/generate",
            json={"model": "gemma2:2b", "prompt": prompt, "stream": False},
            timeout=30
        )
        result = response.json()
        return json.loads(result.get("response", "{}"))
    except:
        return {"required_skills": [], "experience_years": 0, "education_level": "", "key_responsibilities": []}


def store_candidate_in_neo4j(candidate_id: str, email: str, name: str, entities: dict):
    """Store candidate in Neo4j with dynamic properties"""
    driver = GraphDatabase.driver(NEO4J_URL, auth=("neo4j", NEO4J_PASSWORD))
    
    with driver.session() as session:
        # Build dynamic properties for candidate node
        candidate_props = {
            "id": candidate_id,
            "email": email,
            "name": name,
            "experienceYears": entities.get("experience_years", 0),
            "createdAt": "datetime()",
            "status": "active"
        }
        
        # Add ALL other extracted fields dynamically
        for key, value in entities.items():
            if key not in ['skills', 'experience_years'] and value:
                # Convert to Neo4j-friendly format
                if isinstance(value, list):
                    candidate_props[key] = value
                elif isinstance(value, (str, int, float, bool)):
                    candidate_props[key] = value
        
        # Build Cypher SET clause dynamically
        set_clauses = []
        params = {"email": email}
        
        for key, value in candidate_props.items():
            if key == "createdAt":
                # Only set createdAt if candidate is new (use ON CREATE)
                set_clauses.append("c.createdAt = COALESCE(c.createdAt, datetime())")
            elif key == "email":
                # Skip email in SET since it's used in MERGE
                continue
            else:
                param_name = f"prop_{key}"
                set_clauses.append(f"c.{key} = ${param_name}")
                params[param_name] = value
        
        set_clause = ", ".join(set_clauses)
        
        # MERGE by email (unique constraint) instead of id
        query = f"""
            MERGE (c:Candidate {{email: $email}})
            ON CREATE SET c.createdAt = datetime()
            SET {set_clause}
        """
        
        session.run(query, **params)
        logger.info(f"Stored candidate with properties: {list(candidate_props.keys())}")
        
        # Store skills with relationships (use email to find candidate)
        skills = entities.get("skills", [])
        for skill in skills:
            if skill and isinstance(skill, str):
                session.run("""
                    MATCH (c:Candidate {email: $email})
                    MERGE (s:Skill {normalizedName: toLower($skill)})
                    SET s.name = $skill
                    MERGE (c)-[:HAS_SKILL]->(s)
                """, email=email, skill=skill.strip())
        
        logger.info(f"Stored {len(skills)} skills for candidate {candidate_id}")
    
    driver.close()


def store_job_in_neo4j(job_id: str, title: str, company: str, job_data: dict):
    """Store job in Neo4j"""
    driver = GraphDatabase.driver(NEO4J_URL, auth=("neo4j", NEO4J_PASSWORD))
    
    with driver.session() as session:
        session.run("""
            MERGE (j:Job {id: $id})
            SET j.title = $title,
                j.company = $company,
                j.experienceYears = $exp_years,
                j.createdAt = datetime(),
                j.status = 'active'
        """, id=job_id, title=title, company=company, exp_years=job_data.get("experience_years", 0))
        
        for skill in job_data.get("required_skills", []):
            session.run("""
                MATCH (j:Job {id: $id})
                MERGE (s:Skill {normalizedName: toLower($skill)})
                SET s.name = $skill
                MERGE (j)-[:REQUIRES_SKILL]->(s)
            """, id=job_id, skill=skill)
    
    driver.close()


@app.get("/talent-pool")
async def get_talent_pool():
    """Get all candidates in the talent pool"""
    try:
        driver = GraphDatabase.driver(NEO4J_URL, auth=("neo4j", NEO4J_PASSWORD))
        
        with driver.session() as session:
            result = session.run("""
                MATCH (c:Candidate)
                OPTIONAL MATCH (c)-[:HAS_SKILL]->(s:Skill)
                WITH c, collect(s.name) as skills
                RETURN c.id as id, c.name as name, c.email as email,
                       c.experienceYears as experience_years, skills
                ORDER BY c.createdAt DESC
            """)
            
            candidates = []
            for record in result:
                candidates.append({
                    "id": record["id"],
                    "name": record["name"],
                    "email": record["email"],
                    "experience_years": record["experience_years"],
                    "skills": record["skills"]
                })
        
        driver.close()
        return candidates
        
    except Exception as e:
        raise HTTPException(500, f"Error fetching talent pool: {str(e)}")


@app.get("/jobs")
async def get_jobs():
    """Get all posted jobs"""
    try:
        driver = GraphDatabase.driver(NEO4J_URL, auth=("neo4j", NEO4J_PASSWORD))
        
        with driver.session() as session:
            result = session.run("""
                MATCH (j:Job)
                RETURN j.id as id, j.title as title, j.company as company,
                       j.createdAt as created_at
                ORDER BY j.createdAt DESC
            """)
            
            jobs = []
            for record in result:
                jobs.append({
                    "id": record["id"],
                    "title": record["title"],
                    "company": record["company"],
                    "created_at": str(record["created_at"])
                })
        
        driver.close()
        return jobs
        
    except Exception as e:
        raise HTTPException(500, f"Error fetching jobs: {str(e)}")


@app.get("/rankings/{job_id}")
async def get_rankings_with_explanations(job_id: str):
    """Get ranked candidates with XAI explanations for a job"""
    try:
        driver = GraphDatabase.driver(NEO4J_URL, auth=("neo4j", NEO4J_PASSWORD))
        
        with driver.session() as session:
            # Get job details
            job_result = session.run("""
                MATCH (j:Job {id: $job_id})
                OPTIONAL MATCH (j)-[:REQUIRES_SKILL]->(s:Skill)
                WITH j, collect(s.name) as required_skills
                RETURN j.title as title, required_skills
            """, job_id=job_id)
            
            job_record = job_result.single()
            if not job_record:
                raise HTTPException(404, "Job not found")
            
            job_title = job_record["title"]
            required_skills = job_record["required_skills"]
            
            # Get matched candidates with details
            candidates_result = session.run("""
                MATCH (c:Candidate)-[m:MATCHED_FOR]->(j:Job {id: $job_id})
                OPTIONAL MATCH (c)-[:HAS_SKILL]->(s:Skill)
                WITH c, m, j, collect(DISTINCT s.name) as all_skills
                OPTIONAL MATCH (j)-[:REQUIRES_SKILL]->(req:Skill)
                OPTIONAL MATCH (c)-[:HAS_SKILL]->(req)
                WITH c, m, j, all_skills, collect(DISTINCT req.name) as matching_skills
                RETURN c.id as id, c.name as name, c.email as email,
                       c.experienceYears as experience_years,
                       m.score as score, m.explanation as explanation,
                       j.title as job_title, all_skills, matching_skills,
                       m.matching_skills as match_count, m.total_required as total_required
                ORDER BY m.score DESC
                LIMIT 10
            """, job_id=job_id)
            
            candidates = []
            for record in candidates_result:
                # Use stored explanation if available, otherwise generate
                explanation = record.get("explanation")
                if not explanation:
                    explanation = generate_explanation(
                        candidate_name=record["name"],
                        score=record["score"],
                        matching_skills=record["matching_skills"],
                        all_skills=record["all_skills"],
                        required_skills=required_skills,
                        experience_years=record["experience_years"],
                        job_title=job_title
                    )
                
                candidates.append({
                    "id": record["id"],
                    "name": record["name"],
                    "email": record["email"],
                    "experience_years": record["experience_years"],
                    "score": float(record["score"]),
                    "matching_skills": record["matching_skills"],
                    "all_skills": record["all_skills"],
                    "explanation": explanation
                })
        
        driver.close()
        return {"job_id": job_id, "candidates": candidates}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting rankings: {e}", exc_info=True)
        raise HTTPException(500, f"Error fetching rankings: {str(e)}")


def generate_explanation(candidate_name: str, score: float, matching_skills: list, 
                        all_skills: list, required_skills: list, experience_years: int, 
                        job_title: str) -> str:
    """Generate explainable AI explanation for why a candidate matches"""
    
    match_count = len(matching_skills)
    total_required = len(required_skills)
    match_percentage = int((match_count / total_required * 100) if total_required > 0 else 0)
    
    missing_skills = [s for s in required_skills if s not in matching_skills]
    extra_skills = [s for s in all_skills if s not in required_skills]
    
    explanation_parts = []
    
    # Main matching reason
    if match_percentage >= 80:
        explanation_parts.append(f"✅ <strong>Excellent match</strong> - {candidate_name} has {match_count} out of {total_required} required skills ({match_percentage}%).")
    elif match_percentage >= 50:
        explanation_parts.append(f"👍 <strong>Good match</strong> - {candidate_name} has {match_count} out of {total_required} required skills ({match_percentage}%).")
    else:
        explanation_parts.append(f"⚠️ <strong>Partial match</strong> - {candidate_name} has {match_count} out of {total_required} required skills ({match_percentage}%).")
    
    # Matching skills
    if matching_skills:
        skills_text = ", ".join(matching_skills[:5])
        if len(matching_skills) > 5:
            skills_text += f" and {len(matching_skills) - 5} more"
        explanation_parts.append(f"<strong>Matching skills:</strong> {skills_text}.")
    
    # Missing skills (if any)
    if missing_skills and len(missing_skills) <= 3:
        explanation_parts.append(f"<strong>Gap skills:</strong> {', '.join(missing_skills)}.")
    
    # Bonus skills
    if extra_skills:
        bonus = extra_skills[:3]
        explanation_parts.append(f"<strong>Additional skills:</strong> {', '.join(bonus)} could be valuable.")
    
    # Experience consideration
    if experience_years > 0:
        explanation_parts.append(f"<strong>Experience:</strong> {experience_years} years of professional experience.")
    
    return " ".join(explanation_parts)


# ==================== AUTHENTICATION ENDPOINTS ====================

class LoginRequest(BaseModel):
    email: str
    password: str

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    name: str
    role: Optional[str] = "user"

@app.post("/auth/login")
async def login(credentials: LoginRequest):
    """Login and get JWT token"""
    user = authenticate_user(credentials.email, credentials.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    access_token = create_access_token(data={"sub": user["email"], "role": user["role"]})
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": user
    }

@app.post("/auth/register")
async def register(user_data: RegisterRequest, admin_user: dict = Depends(require_admin)):
    """Register new user (admin only)"""
    try:
        create_user(
            email=user_data.email,
            password=user_data.password,
            name=user_data.name,
            role=user_data.role
        )
        return {"message": "User created successfully", "email": user_data.email}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error creating user: {str(e)}")

@app.get("/auth/me")
async def get_me(current_user: dict = Depends(get_current_user)):
    """Get current user info"""
    return current_user

# ==================== MONITORING ENDPOINTS ====================

@app.get("/monitoring/health")
async def monitoring_health():
    """Comprehensive health check"""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "services": {
            "neo4j": check_neo4j_health(),
            "ollama": check_ollama_health(),
            "minio": check_minio_health()
        },
        "minio_connected": check_minio_connection()
    }

@app.get("/monitoring/metrics")
async def get_metrics(current_user: dict = Depends(get_current_user)):
    """Get system metrics"""
    return {
        "system": get_system_metrics(),
        "database": get_database_stats(),
        "timestamp": datetime.utcnow().isoformat()
    }

@app.get("/monitoring/activity")
async def get_activity(limit: int = 50, current_user: dict = Depends(get_current_user)):
    """Get recent system activity"""
    return get_recent_activity(limit=limit)

# ==================== ANALYTICS ENDPOINTS ====================

@app.get("/analytics/dashboard")
async def get_dashboard(current_user: dict = Depends(get_current_user)):
    """Get dashboard statistics"""
    return get_dashboard_stats()

@app.get("/analytics/skills")
async def get_skills_analytics(current_user: dict = Depends(get_current_user)):
    """Get skill analytics"""
    return get_skill_analytics()

@app.get("/analytics/jobs")
async def get_jobs_analytics(current_user: dict = Depends(get_current_user)):
    """Get job analytics"""
    return get_job_analytics()

@app.get("/analytics/users")
async def get_users_analytics(admin_user: dict = Depends(require_admin)):
    """Get user activity analytics (admin only)"""
    return get_user_activity()

# ==================== ADMIN ENDPOINTS ====================

@app.get("/admin/users")
async def list_users(admin_user: dict = Depends(require_admin)):
    """List all users (admin only)"""
    driver = get_db_driver()
    with driver.session() as session:
        result = session.run("""
            MATCH (u:User)
            RETURN u.email as email, u.name as name, u.role as role, 
                   u.status as status, u.createdAt as created_at
            ORDER BY u.createdAt DESC
        """)
        users = [
            {
                "email": r["email"],
                "name": r["name"],
                "role": r["role"],
                "status": r["status"],
                "created_at": str(r["created_at"])
            }
            for r in result
        ]
    driver.close()
    return users

@app.put("/admin/users/{email}/role")
async def update_user_role(
    email: str,
    role: str,
    admin_user: dict = Depends(require_admin)
):
    """Update user role (admin only)"""
    if role not in ["user", "admin", "recruiter"]:
        raise HTTPException(status_code=400, detail="Invalid role")
    
    driver = get_db_driver()
    with driver.session() as session:
        session.run("""
            MATCH (u:User {email: $email})
            SET u.role = $role
        """, email=email, role=role)
    driver.close()
    return {"message": f"User {email} role updated to {role}"}

@app.put("/admin/users/{email}/status")
async def update_user_status(
    email: str,
    status: str,
    admin_user: dict = Depends(require_admin)
):
    """Update user status (admin only)"""
    if status not in ["active", "inactive", "suspended"]:
        raise HTTPException(status_code=400, detail="Invalid status")
    
    driver = get_db_driver()
    with driver.session() as session:
        session.run("""
            MATCH (u:User {email: $email})
            SET u.status = $status
        """, email=email, status=status)
    driver.close()
    return {"message": f"User {email} status updated to {status}"}

@app.delete("/admin/users/{email}")
async def delete_user(email: str, admin_user: dict = Depends(require_admin)):
    """Delete user (admin only)"""
    driver = get_db_driver()
    with driver.session() as session:
        session.run("MATCH (u:User {email: $email}) DETACH DELETE u", email=email)
    driver.close()
    return {"message": f"User {email} deleted"}

@app.delete("/admin/candidates/{candidate_id}")
async def delete_candidate(candidate_id: str, admin_user: dict = Depends(require_admin)):
    """Delete candidate (admin only)"""
    driver = get_db_driver()
    with driver.session() as session:
        session.run("MATCH (c:Candidate {id: $id}) DETACH DELETE c", id=candidate_id)
    driver.close()
    return {"message": f"Candidate {candidate_id} deleted"}

@app.delete("/admin/jobs/{job_id}")
async def delete_job(job_id: str, admin_user: dict = Depends(require_admin)):
    """Delete job (admin only)"""
    driver = get_db_driver()
    with driver.session() as session:
        session.run("MATCH (j:Job {id: $id}) DETACH DELETE j", id=job_id)
    driver.close()
    return {"message": f"Job {job_id} deleted"}

@app.get("/admin/system/config")
async def get_system_config(admin_user: dict = Depends(require_admin)):
    """Get system configuration (admin only)"""
    return {
        "neo4j_url": NEO4J_URL,
        "ollama_url": OLLAMA_URL,
        "minio_endpoint": MINIO_ENDPOINT,
        "bucket_name": BUCKET_NAME
    }

# ==================== HEALTH ENDPOINT ====================

@app.get("/health")
async def health():
    """Basic health check (public)"""
    return {
        "status": "healthy",
        "minio_connected": check_minio_connection(),
        "neo4j_url": NEO4J_URL,
        "ollama_url": OLLAMA_URL
    }


def check_minio_connection():
    try:
        minio_client.bucket_exists(BUCKET_NAME)
        return True
    except:
        return False


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8300)

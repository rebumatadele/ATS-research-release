"""
Analytics and Reporting System
"""
from datetime import datetime, timedelta
from neo4j import GraphDatabase
import os

NEO4J_URL = os.getenv("NEO4J_URL", "bolt://neo4j:7687")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "change-this-password")


def get_db_driver():
    """Get Neo4j driver"""
    return GraphDatabase.driver(NEO4J_URL, auth=("neo4j", NEO4J_PASSWORD))


def get_dashboard_stats():
    """Get dashboard statistics"""
    try:
        driver = get_db_driver()
        with driver.session() as session:
            stats = {}
            
            # Total counts
            result = session.run("MATCH (c:Candidate) RETURN count(c) as total")
            stats["total_candidates"] = result.single()["total"]
            
            result = session.run("MATCH (j:Job) RETURN count(j) as total")
            stats["total_jobs"] = result.single()["total"]
            
            result = session.run("MATCH (s:Skill) RETURN count(s) as total")
            stats["total_skills"] = result.single()["total"]
            
            result = session.run("MATCH (u:User) RETURN count(u) as total")
            stats["total_users"] = result.single()["total"]
            
            # Active matches
            result = session.run("MATCH ()-[m:MATCHED_FOR]->() RETURN count(m) as total")
            stats["total_matches"] = result.single()["total"]
            
            # Candidates by experience
            result = session.run("""
                MATCH (c:Candidate)
                WITH c.experienceYears as exp
                RETURN 
                    CASE 
                        WHEN exp < 2 THEN '0-2 years'
                        WHEN exp < 5 THEN '2-5 years'
                        WHEN exp < 10 THEN '5-10 years'
                        ELSE '10+ years'
                    END as range,
                    count(*) as count
                ORDER BY range
            """)
            stats["candidates_by_experience"] = [
                {"range": r["range"], "count": r["count"]}
                for r in result
            ]
            
            # Top skills
            result = session.run("""
                MATCH (s:Skill)<-[:HAS_SKILL]-(c:Candidate)
                RETURN s.name as skill, count(c) as candidate_count
                ORDER BY candidate_count DESC
                LIMIT 20
            """)
            stats["top_skills"] = [
                {"skill": r["skill"], "count": r["candidate_count"]}
                for r in result
            ]
            
            # Jobs by status
            result = session.run("""
                MATCH (j:Job)
                RETURN j.status as status, count(j) as count
            """)
            stats["jobs_by_status"] = [
                {"status": r["status"], "count": r["count"]}
                for r in result
            ]
            
            # Recent activity (last 7 days)
            week_ago = datetime.utcnow() - timedelta(days=7)
            result = session.run("""
                MATCH (c:Candidate)
                WHERE c.createdAt >= datetime($week_ago)
                RETURN count(c) as count
            """, week_ago=week_ago.isoformat())
            stats["candidates_last_7_days"] = result.single()["count"]
            
            result = session.run("""
                MATCH (j:Job)
                WHERE j.createdAt >= datetime($week_ago)
                RETURN count(j) as count
            """, week_ago=week_ago.isoformat())
            stats["jobs_last_7_days"] = result.single()["count"]
            
            # Average match score
            result = session.run("""
                MATCH ()-[m:MATCHED_FOR]->()
                RETURN avg(m.score) as avg_score, max(m.score) as max_score, min(m.score) as min_score
            """)
            match_record = result.single()
            if match_record and match_record["avg_score"]:
                stats["match_statistics"] = {
                    "average_score": round(float(match_record["avg_score"]), 2),
                    "max_score": round(float(match_record["max_score"]), 2),
                    "min_score": round(float(match_record["min_score"]), 2)
                }
            else:
                stats["match_statistics"] = {"average_score": 0, "max_score": 0, "min_score": 0}
            
        driver.close()
        return stats
    except Exception as e:
        return {"error": str(e)}


def get_skill_analytics():
    """Get detailed skill analytics"""
    try:
        driver = get_db_driver()
        with driver.session() as session:
            # Skill distribution
            result = session.run("""
                MATCH (c:Candidate)-[:HAS_SKILL]->(s:Skill)
                WITH c, count(s) as skill_count
                RETURN 
                    CASE
                        WHEN skill_count < 5 THEN '1-5 skills'
                        WHEN skill_count < 10 THEN '5-10 skills'
                        WHEN skill_count < 20 THEN '10-20 skills'
                        ELSE '20+ skills'
                    END as range,
                    count(c) as candidate_count
                ORDER BY range
            """)
            
            distribution = [
                {"range": r["range"], "count": r["count"]}
                for r in result
            ]
            
            # Most in-demand skills (required by most jobs)
            result = session.run("""
                MATCH (j:Job)-[:REQUIRES_SKILL]->(s:Skill)
                RETURN s.name as skill, count(j) as job_count
                ORDER BY job_count DESC
                LIMIT 20
            """)
            
            in_demand = [
                {"skill": r["skill"], "job_count": r["job_count"]}
                for r in result
            ]
            
        driver.close()
        return {
            "skill_distribution": distribution,
            "in_demand_skills": in_demand
        }
    except Exception as e:
        return {"error": str(e)}


def get_job_analytics():
    """Get job posting analytics"""
    try:
        driver = get_db_driver()
        with driver.session() as session:
            # Jobs with most matches
            result = session.run("""
                MATCH (j:Job)<-[:MATCHED_FOR]-(c:Candidate)
                WITH j, count(c) as match_count, avg(c.experienceYears) as avg_exp
                RETURN j.title as title, j.company as company, match_count, avg_exp
                ORDER BY match_count DESC
                LIMIT 10
            """)
            
            top_jobs = [
                {
                    "title": r["title"],
                    "company": r["company"],
                    "match_count": r["match_count"],
                    "avg_experience": round(float(r["avg_exp"] or 0), 1)
                }
                for r in result
            ]
            
            # Average candidates per job
            result = session.run("""
                MATCH (j:Job)<-[:MATCHED_FOR]-(c:Candidate)
                WITH j, count(c) as candidate_count
                RETURN avg(candidate_count) as avg_candidates
            """)
            avg_candidates = result.single()["avg_candidates"] or 0
            
        driver.close()
        return {
            "top_jobs_by_matches": top_jobs,
            "average_candidates_per_job": round(float(avg_candidates), 1)
        }
    except Exception as e:
        return {"error": str(e)}


def get_user_activity():
    """Get user activity analytics"""
    try:
        driver = get_db_driver()
        with driver.session() as session:
            # Users by role
            result = session.run("""
                MATCH (u:User)
                RETURN u.role as role, count(u) as count
            """)
            
            users_by_role = [
                {"role": r["role"], "count": r["count"]}
                for r in result
            ]
            
            # Active users (created candidates or jobs)
            result = session.run("""
                MATCH (u:User)
                OPTIONAL MATCH (c:Candidate {email: u.email})
                OPTIONAL MATCH (j:Job)
                WITH u, count(DISTINCT c) as candidate_count, count(DISTINCT j) as job_count
                WHERE candidate_count > 0 OR job_count > 0
                RETURN u.email as email, u.name as name, candidate_count, job_count
                ORDER BY candidate_count DESC, job_count DESC
                LIMIT 10
            """)
            
            active_users = [
                {
                    "email": r["email"],
                    "name": r["name"],
                    "candidates_created": r["candidate_count"],
                    "jobs_created": r["job_count"]
                }
                for r in result
            ]
            
        driver.close()
        return {
            "users_by_role": users_by_role,
            "active_users": active_users
        }
    except Exception as e:
        return {"error": str(e)}

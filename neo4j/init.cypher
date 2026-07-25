// ============================================================
// ATS Graph Database Schema Initialization
// ============================================================
// This script initializes the Neo4j database with:
// - Node labels and constraints
// - Indexes for performance
// - Relationships
// - Initial setup for graph algorithms
// ============================================================

// ==================== CONSTRAINTS ====================
// Ensure data integrity and uniqueness

// Candidate constraints
CREATE CONSTRAINT candidate_id IF NOT EXISTS
FOR (c:Candidate) REQUIRE c.id IS UNIQUE;

CREATE CONSTRAINT candidate_email IF NOT EXISTS
FOR (c:Candidate) REQUIRE c.email IS UNIQUE;

// Job constraints
CREATE CONSTRAINT job_id IF NOT EXISTS
FOR (j:Job) REQUIRE j.id IS UNIQUE;

// Skill constraints
CREATE CONSTRAINT skill_name IF NOT EXISTS
FOR (s:Skill) REQUIRE s.normalizedName IS UNIQUE;

// Company constraints
CREATE CONSTRAINT company_name IF NOT EXISTS
FOR (c:Company) REQUIRE c.name IS UNIQUE;

// Education Institution constraints
CREATE CONSTRAINT institution_name IF NOT EXISTS
FOR (i:Institution) REQUIRE i.name IS UNIQUE;

// Certification constraints
CREATE CONSTRAINT certification_name IF NOT EXISTS
FOR (cert:Certification) REQUIRE cert.name IS UNIQUE;

// Industry constraints
CREATE CONSTRAINT industry_name IF NOT EXISTS
FOR (ind:Industry) REQUIRE ind.name IS UNIQUE;

// Match constraints
CREATE CONSTRAINT match_id IF NOT EXISTS
FOR (m:Match) REQUIRE m.id IS UNIQUE;

// ==================== INDEXES ====================
// Optimize query performance

// Candidate indexes
CREATE INDEX candidate_created IF NOT EXISTS
FOR (c:Candidate) ON (c.createdAt);

CREATE INDEX candidate_status IF NOT EXISTS
FOR (c:Candidate) ON (c.status);

CREATE INDEX candidate_location IF NOT EXISTS
FOR (c:Candidate) ON (c.location);

// Job indexes
CREATE INDEX job_created IF NOT EXISTS
FOR (j:Job) ON (j.createdAt);

CREATE INDEX job_status IF NOT EXISTS
FOR (j:Job) ON (j.status);

CREATE INDEX job_title IF NOT EXISTS
FOR (j:Job) ON (j.title);

CREATE INDEX job_location IF NOT EXISTS
FOR (j:Job) ON (j.location);

// Skill indexes
CREATE INDEX skill_category IF NOT EXISTS
FOR (s:Skill) ON (s.category);

CREATE INDEX skill_level IF NOT EXISTS
FOR (s:Skill) ON (s.level);

// Full-text search indexes
CREATE FULLTEXT INDEX candidate_search IF NOT EXISTS
FOR (c:Candidate) ON EACH [c.summary, c.objectives];

CREATE FULLTEXT INDEX job_search IF NOT EXISTS
FOR (j:Job) ON EACH [j.title, j.description, j.requirements];

CREATE FULLTEXT INDEX skill_search IF NOT EXISTS
FOR (s:Skill) ON EACH [s.name, s.normalizedName, s.synonyms];

// ==================== VECTOR INDEXES (Neo4j 5.x) ====================
// For semantic similarity search using embeddings

CREATE VECTOR INDEX candidate_embedding IF NOT EXISTS
FOR (c:Candidate) ON (c.embedding)
OPTIONS {indexConfig: {
 `vector.dimensions`: 384,
 `vector.similarity_function`: 'cosine'
}};

CREATE VECTOR INDEX job_embedding IF NOT EXISTS
FOR (j:Job) ON (j.embedding)
OPTIONS {indexConfig: {
 `vector.dimensions`: 384,
 `vector.similarity_function`: 'cosine'
}};

CREATE VECTOR INDEX skill_embedding IF NOT EXISTS
FOR (s:Skill) ON (s.embedding)
OPTIONS {indexConfig: {
 `vector.dimensions`: 384,
 `vector.similarity_function`: 'cosine'
}};

// ==================== COMPOSITE INDEXES ====================
// Multi-property indexes for complex queries

CREATE INDEX candidate_status_created IF NOT EXISTS
FOR (c:Candidate) ON (c.status, c.createdAt);

CREATE INDEX job_status_created IF NOT EXISTS
FOR (j:Job) ON (j.status, j.createdAt);

// ==================== INITIAL SKILL TAXONOMY ====================
// Create common skill categories and skills

// Programming Languages
MERGE (cat_prog:SkillCategory {name: 'Programming Languages'})
SET cat_prog.description = 'Programming and scripting languages';

MERGE (s_python:Skill {normalizedName: 'python'})
SET s_python.name = 'Python',
    s_python.category = 'Programming Languages',
    s_python.synonyms = ['py', 'python3'],
    s_python.popularity = 100;

MERGE (s_javascript:Skill {normalizedName: 'javascript'})
SET s_javascript.name = 'JavaScript',
    s_javascript.category = 'Programming Languages',
    s_javascript.synonyms = ['js', 'ecmascript', 'node', 'nodejs'],
    s_javascript.popularity = 100;

MERGE (s_java:Skill {normalizedName: 'java'})
SET s_java.name = 'Java',
    s_java.category = 'Programming Languages',
    s_java.synonyms = ['jdk', 'jvm'],
    s_java.popularity = 95;

MERGE (s_csharp:Skill {normalizedName: 'csharp'})
SET s_csharp.name = 'C#',
    s_csharp.category = 'Programming Languages',
    s_csharp.synonyms = ['c-sharp', 'dotnet', '.net'],
    s_csharp.popularity = 85;

MERGE (s_sql:Skill {normalizedName: 'sql'})
SET s_sql.name = 'SQL',
    s_sql.category = 'Programming Languages',
    s_sql.synonyms = ['structured query language', 'tsql', 'plsql'],
    s_sql.popularity = 90;

// Frameworks
MERGE (cat_frameworks:SkillCategory {name: 'Frameworks'})
SET cat_frameworks.description = 'Software frameworks and libraries';

MERGE (s_react:Skill {normalizedName: 'react'})
SET s_react.name = 'React',
    s_react.category = 'Frameworks',
    s_react.synonyms = ['reactjs', 'react.js'],
    s_react.popularity = 95;

MERGE (s_angular:Skill {normalizedName: 'angular'})
SET s_angular.name = 'Angular',
    s_angular.category = 'Frameworks',
    s_angular.synonyms = ['angularjs', 'angular2'],
    s_angular.popularity = 80;

MERGE (s_django:Skill {normalizedName: 'django'})
SET s_django.name = 'Django',
    s_django.category = 'Frameworks',
    s_django.synonyms = ['django framework'],
    s_django.popularity = 75;

MERGE (s_spring:Skill {normalizedName: 'spring'})
SET s_spring.name = 'Spring',
    s_spring.category = 'Frameworks',
    s_spring.synonyms = ['spring boot', 'spring framework'],
    s_spring.popularity = 85;

// Cloud Platforms
MERGE (cat_cloud:SkillCategory {name: 'Cloud Platforms'})
SET cat_cloud.description = 'Cloud computing platforms and services';

MERGE (s_aws:Skill {normalizedName: 'aws'})
SET s_aws.name = 'AWS',
    s_aws.category = 'Cloud Platforms',
    s_aws.synonyms = ['amazon web services', 'amazon aws'],
    s_aws.popularity = 95;

MERGE (s_azure:Skill {normalizedName: 'azure'})
SET s_azure.name = 'Azure',
    s_azure.category = 'Cloud Platforms',
    s_azure.synonyms = ['microsoft azure', 'azure cloud'],
    s_azure.popularity = 90;

MERGE (s_gcp:Skill {normalizedName: 'gcp'})
SET s_gcp.name = 'GCP',
    s_gcp.category = 'Cloud Platforms',
    s_gcp.synonyms = ['google cloud', 'google cloud platform'],
    s_gcp.popularity = 80;

// Databases
MERGE (cat_db:SkillCategory {name: 'Databases'})
SET cat_db.description = 'Database systems and technologies';

MERGE (s_postgresql:Skill {normalizedName: 'postgresql'})
SET s_postgresql.name = 'PostgreSQL',
    s_postgresql.category = 'Databases',
    s_postgresql.synonyms = ['postgres', 'psql'],
    s_postgresql.popularity = 85;

MERGE (s_mongodb:Skill {normalizedName: 'mongodb'})
SET s_mongodb.name = 'MongoDB',
    s_mongodb.category = 'Databases',
    s_mongodb.synonyms = ['mongo'],
    s_mongodb.popularity = 80;

MERGE (s_mysql:Skill {normalizedName: 'mysql'})
SET s_mysql.name = 'MySQL',
    s_mysql.category = 'Databases',
    s_mysql.synonyms = ['my sql'],
    s_mysql.popularity = 85;

MERGE (s_redis:Skill {normalizedName: 'redis'})
SET s_redis.name = 'Redis',
    s_redis.category = 'Databases',
    s_redis.synonyms = ['redis cache'],
    s_redis.popularity = 75;

// Soft Skills
MERGE (cat_soft:SkillCategory {name: 'Soft Skills'})
SET cat_soft.description = 'Interpersonal and communication skills';

MERGE (s_leadership:Skill {normalizedName: 'leadership'})
SET s_leadership.name = 'Leadership',
    s_leadership.category = 'Soft Skills',
    s_leadership.synonyms = ['team leadership', 'leading teams'],
    s_leadership.popularity = 90;

MERGE (s_communication:Skill {normalizedName: 'communication'})
SET s_communication.name = 'Communication',
    s_communication.category = 'Soft Skills',
    s_communication.synonyms = ['verbal communication', 'written communication'],
    s_communication.popularity = 95;

MERGE (s_problemsolving:Skill {normalizedName: 'problem-solving'})
SET s_problemsolving.name = 'Problem Solving',
    s_problemsolving.category = 'Soft Skills',
    s_problemsolving.synonyms = ['analytical thinking', 'critical thinking'],
    s_problemsolving.popularity = 90;

// ==================== GRAPH DATA SCIENCE SETUP ====================
// Project the graph for GDS algorithms

// Note: These projections will be created dynamically by the matching engine
// when running specific algorithms, but we document the structure here

// Example projection for skill similarity:
// CALL gds.graph.project(
//   'skill-network',
//   'Skill',
//   {
//     SIMILAR_TO: {orientation: 'UNDIRECTED'}
//   }
// );

// Example projection for candidate-skill matching:
// CALL gds.graph.project(
//   'candidate-skill-job',
//   ['Candidate', 'Skill', 'Job'],
//   {
//     HAS_SKILL: {orientation: 'UNDIRECTED'},
//     REQUIRES_SKILL: {orientation: 'UNDIRECTED'}
//   }
// );

// ==================== UTILITY PROCEDURES ====================
// Create stored procedures for common operations

// Note: These would typically be implemented as APOC procedures
// or custom Neo4j procedures in Java. Here we document the expected interface.

// Procedure: Calculate skill match percentage
// CALL ats.calculateSkillMatch(candidateId, jobId) YIELD score

// Procedure: Find similar candidates
// CALL ats.findSimilarCandidates(candidateId, limit) YIELD candidate, similarity

// Procedure: Update skill embeddings
// CALL ats.updateSkillEmbeddings() YIELD processed, errors

// ==================== SAMPLE DATA (for testing) ====================
// Uncomment to add sample data

/*
// Sample Company
MERGE (comp:Company {name: 'TechCorp Inc.'})
SET comp.industry = 'Technology',
    comp.size = '1000-5000',
    comp.location = 'San Francisco, CA';

// Sample Job
CREATE (job:Job {
    id: 'job-001',
    title: 'Senior Full Stack Developer',
    description: 'We are looking for an experienced full stack developer...',
    location: 'San Francisco, CA',
    type: 'Full-time',
    status: 'active',
    createdAt: datetime(),
    salaryMin: 120000,
    salaryMax: 180000
})
WITH job
MATCH (comp:Company {name: 'TechCorp Inc.'})
CREATE (comp)-[:POSTED]->(job);

// Link job to required skills
MATCH (job:Job {id: 'job-001'})
MATCH (s_python:Skill {normalizedName: 'python'})
MATCH (s_react:Skill {normalizedName: 'react'})
MATCH (s_postgresql:Skill {normalizedName: 'postgresql'})
CREATE (job)-[:REQUIRES_SKILL {importance: 9, yearsRequired: 5}]->(s_python)
CREATE (job)-[:REQUIRES_SKILL {importance: 8, yearsRequired: 3}]->(s_react)
CREATE (job)-[:REQUIRES_SKILL {importance: 7, yearsRequired: 3}]->(s_postgresql);

// Sample Candidate
CREATE (cand:Candidate {
    id: 'cand-001',
    email: 'john.doe@example.com',
    firstName: 'John',
    lastName: 'Doe',
    location: 'San Francisco, CA',
    status: 'active',
    createdAt: datetime(),
    yearsExperience: 7,
    summary: 'Experienced full stack developer with strong Python and React skills'
})
WITH cand
MATCH (s_python:Skill {normalizedName: 'python'})
MATCH (s_react:Skill {normalizedName: 'react'})
MATCH (s_django:Skill {normalizedName: 'django'})
CREATE (cand)-[:HAS_SKILL {years: 6, proficiency: 'expert'}]->(s_python)
CREATE (cand)-[:HAS_SKILL {years: 4, proficiency: 'advanced'}]->(s_react)
CREATE (cand)-[:HAS_SKILL {years: 5, proficiency: 'expert'}]->(s_django);
*/

// ==================== VERIFICATION ====================
// Show schema summary

CALL db.schema.visualization();

// Return statistics
CALL apoc.meta.stats() YIELD labelCount, relTypeCount, propertyKeyCount
RETURN labelCount, relTypeCount, propertyKeyCount;


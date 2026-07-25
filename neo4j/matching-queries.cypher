// ============================================================
// ATS Graph Matching Queries
// ============================================================
// These Cypher queries implement the core matching logic
// for the ATS system using graph algorithms and pattern matching
// ============================================================

// ==================== 1. BASIC SKILL MATCH ====================
// Find candidates with overlapping skills for a job
// Returns candidates ranked by skill overlap percentage

// Parameters: $jobId
MATCH (job:Job {id: $jobId})-[req:REQUIRES_SKILL]->(requiredSkill:Skill)
WITH job, collect(DISTINCT requiredSkill) AS requiredSkills, 
     collect(DISTINCT {skill: requiredSkill, importance: req.importance}) AS requirements,
     sum(req.importance) AS totalImportance

MATCH (candidate:Candidate)-[has:HAS_SKILL]->(skill:Skill)
WHERE skill IN requiredSkills
WITH job, candidate, requiredSkills, requirements, totalImportance,
     collect(DISTINCT skill) AS matchedSkills,
     collect(DISTINCT {skill: skill, years: has.years, proficiency: has.proficiency}) AS candidateSkills

WITH job, candidate, requiredSkills, matchedSkills, candidateSkills, requirements, totalImportance,
     size(matchedSkills) AS matchCount,
     size(requiredSkills) AS requiredCount,
     (toFloat(size(matchedSkills)) / size(requiredSkills)) * 100 AS matchPercentage

// Calculate weighted skill score
UNWIND requirements AS req
OPTIONAL MATCH (candidate)-[has:HAS_SKILL]->(req.skill)
WITH job, candidate, requiredSkills, matchedSkills, matchCount, requiredCount, 
     matchPercentage, totalImportance,
     sum(CASE WHEN has IS NOT NULL THEN req.importance ELSE 0 END) AS weightedScore

RETURN 
    candidate.id AS candidateId,
    candidate.firstName + ' ' + candidate.lastName AS candidateName,
    matchPercentage,
    (weightedScore / totalImportance) * 100 AS weightedMatchScore,
    matchCount,
    requiredCount,
    matchedSkills,
    requiredSkills - matchedSkills AS missingSkills
ORDER BY weightedMatchScore DESC, matchPercentage DESC
LIMIT 100;

// ==================== 2. ADVANCED MATCHING WITH EXPERIENCE ====================
// Match candidates considering skills, experience years, and proficiency

// Parameters: $jobId
MATCH (job:Job {id: $jobId})-[req:REQUIRES_SKILL]->(requiredSkill:Skill)
WITH job, 
     collect({
         skill: requiredSkill, 
         importance: req.importance,
         yearsRequired: coalesce(req.yearsRequired, 0),
         minProficiency: coalesce(req.minProficiency, 'beginner')
     }) AS requirements

MATCH (candidate:Candidate)-[has:HAS_SKILL]->(skill:Skill)
WHERE skill IN [r IN requirements | r.skill]

WITH job, candidate, requirements,
     collect({
         skill: skill,
         years: has.years,
         proficiency: has.proficiency
     }) AS candidateSkills

// Calculate comprehensive match score
UNWIND requirements AS req
OPTIONAL MATCH (candidate)-[has:HAS_SKILL]->(req.skill)

WITH job, candidate, requirements, candidateSkills,
     req,
     CASE 
         WHEN has IS NULL THEN 0
         ELSE 
             // Base importance score
             req.importance * 
             // Years multiplier (0.5 to 1.5)
             (1.0 + (has.years - req.yearsRequired) * 0.1) *
             // Proficiency multiplier
             CASE has.proficiency
                 WHEN 'expert' THEN 1.3
                 WHEN 'advanced' THEN 1.1
                 WHEN 'intermediate' THEN 1.0
                 WHEN 'beginner' THEN 0.7
                 ELSE 1.0
             END
     END AS skillScore

WITH job, candidate, requirements, candidateSkills,
     sum(skillScore) AS totalScore,
     sum(req.importance) AS maxPossibleScore,
     count(req) AS requiredSkillCount,
     sum(CASE WHEN skillScore > 0 THEN 1 ELSE 0 END) AS matchedSkillCount

// Add location and experience bonuses
WITH job, candidate, requirements, candidateSkills,
     totalScore, maxPossibleScore, requiredSkillCount, matchedSkillCount,
     CASE WHEN job.location = candidate.location THEN 5 ELSE 0 END AS locationBonus,
     CASE 
         WHEN candidate.yearsExperience >= coalesce(job.minYearsExperience, 0) THEN 5
         ELSE 0
     END AS experienceBonus

WITH job, candidate, requirements, candidateSkills,
     ((totalScore / maxPossibleScore) * 85 + locationBonus + experienceBonus) AS finalScore,
     (toFloat(matchedSkillCount) / requiredSkillCount) * 100 AS skillCoverage

RETURN 
    candidate.id AS candidateId,
    candidate.firstName + ' ' + candidate.lastName AS candidateName,
    candidate.email AS candidateEmail,
    candidate.location AS candidateLocation,
    candidate.yearsExperience AS yearsExperience,
    round(finalScore) AS matchScore,
    round(skillCoverage) AS skillCoveragePercent,
    matchedSkillCount,
    requiredSkillCount,
    candidateSkills
ORDER BY matchScore DESC
LIMIT 100;

// ==================== 3. GRAPH-BASED SIMILARITY MATCHING ====================
// Find candidates similar to top matches using graph patterns

// Parameters: $jobId, $topCandidateIds (list of known good candidate IDs)
MATCH (topCandidate:Candidate)
WHERE topCandidate.id IN $topCandidateIds

// Find skills of top candidates
MATCH (topCandidate)-[:HAS_SKILL]->(skill:Skill)
WITH collect(DISTINCT skill) AS importantSkills

// Find other candidates with similar skills
MATCH (candidate:Candidate)-[:HAS_SKILL]->(skill:Skill)
WHERE candidate.id NOT IN $topCandidateIds
  AND skill IN importantSkills

WITH candidate, importantSkills,
     collect(DISTINCT skill) AS candidateSkills

WITH candidate,
     size(candidateSkills) AS overlap,
     size(importantSkills) AS totalImportant,
     toFloat(size(candidateSkills)) / size(importantSkills) AS jaccardSimilarity

WHERE jaccardSimilarity > 0.3

RETURN 
    candidate.id AS candidateId,
    candidate.firstName + ' ' + candidate.lastName AS candidateName,
    round(jaccardSimilarity * 100) AS similarityScore,
    overlap AS overlappingSkills
ORDER BY similarityScore DESC
LIMIT 50;

// ==================== 4. PAGERANK FOR SKILL IMPORTANCE ====================
// Calculate importance of skills based on job market demand
// Run this periodically to update skill rankings

CALL gds.graph.project(
    'skill-demand-graph',
    ['Job', 'Skill'],
    'REQUIRES_SKILL'
);

CALL gds.pageRank.stream('skill-demand-graph', {
    maxIterations: 20,
    dampingFactor: 0.85
})
YIELD nodeId, score
WITH gds.util.asNode(nodeId) AS node, score
WHERE node:Skill
WITH node, score
ORDER BY score DESC
LIMIT 100

MATCH (skill:Skill)
WHERE id(skill) = id(node)
SET skill.demandScore = score,
    skill.lastUpdated = datetime()
RETURN skill.name, score;

// Clean up graph projection
CALL gds.graph.drop('skill-demand-graph');

// ==================== 5. DIVERSITY SCORING ====================
// Calculate diversity metrics for a set of matches to mitigate bias

// Parameters: $jobId, $candidateIds
MATCH (candidate:Candidate)
WHERE candidate.id IN $candidateIds

// Aggregate diversity metrics (without PII)
WITH 
    count(DISTINCT candidate.location) AS locationDiversity,
    count(DISTINCT candidate) AS totalCandidates

RETURN 
    locationDiversity,
    totalCandidates,
    toFloat(locationDiversity) / totalCandidates AS locationDiversityScore;

// ==================== 6. COMPANY EXPERIENCE BOOST ====================
// Boost candidates who worked at similar companies or in same industry

// Parameters: $jobId
MATCH (job:Job {id: $jobId})<-[:POSTED]-(company:Company)
MATCH (job)-[:IN_INDUSTRY]->(industry:Industry)

WITH job, company, collect(DISTINCT industry) AS jobIndustries

MATCH (candidate:Candidate)-[worked:WORKED_AT]->(prevCompany:Company)
OPTIONAL MATCH (prevCompany)-[:IN_INDUSTRY]->(candidateIndustry:Industry)

WITH candidate, job, company, jobIndustries,
     collect(DISTINCT prevCompany) AS companies,
     collect(DISTINCT candidateIndustry) AS candidateIndustries

WITH candidate,
     CASE WHEN company IN companies THEN 15 ELSE 0 END AS sameCompanyBonus,
     size([ind IN candidateIndustries WHERE ind IN jobIndustries]) * 3 AS industryBonus

RETURN 
    candidate.id AS candidateId,
    sameCompanyBonus + industryBonus AS experienceBonus;

// ==================== 7. CREATE MATCH RELATIONSHIP ====================
// Store match results in the graph for audit and analysis

// Parameters: $jobId, $candidateId, $matchScore, $explanation
MATCH (job:Job {id: $jobId})
MATCH (candidate:Candidate {id: $candidateId})

MERGE (candidate)-[match:MATCHED_TO]->(job)
SET match.score = $matchScore,
    match.matchedAt = datetime(),
    match.explanation = $explanation,
    match.version = 'v1.0'

RETURN match;

// ==================== 8. SEMANTIC VECTOR SEARCH ====================
// Find candidates using semantic similarity (requires embeddings)

// Parameters: $jobEmbedding (vector), $minScore (float), $limit (int)
CALL db.index.vector.queryNodes('job_embedding', $limit, $jobEmbedding)
YIELD node AS candidate, score
WHERE score >= $minScore
RETURN 
    candidate.id AS candidateId,
    candidate.firstName + ' ' + candidate.lastName AS candidateName,
    round(score * 100) AS semanticMatchScore
ORDER BY score DESC;

// ==================== 9. BATCH MATCHING ====================
// Match multiple candidates against a job efficiently

// Parameters: $jobId, $candidateIds
MATCH (job:Job {id: $jobId})-[req:REQUIRES_SKILL]->(requiredSkill:Skill)
WITH job, collect(requiredSkill) AS requiredSkills, 
     sum(req.importance) AS totalImportance

UNWIND $candidateIds AS candidateId
MATCH (candidate:Candidate {id: candidateId})

OPTIONAL MATCH (candidate)-[has:HAS_SKILL]->(skill:Skill)
WHERE skill IN requiredSkills

WITH job, candidate, requiredSkills, totalImportance,
     collect(DISTINCT skill) AS matchedSkills,
     collect({skill: skill, years: has.years}) AS details

WITH job, candidate, requiredSkills, matchedSkills,
     toFloat(size(matchedSkills)) / size(requiredSkills) * 100 AS matchScore

RETURN 
    candidate.id AS candidateId,
    round(matchScore) AS matchScore
ORDER BY matchScore DESC;

// ==================== 10. MATCH ANALYTICS ====================
// Get analytics for match performance

// Parameters: $jobId
MATCH (job:Job {id: $jobId})
OPTIONAL MATCH (candidate:Candidate)-[match:MATCHED_TO]->(job)

WITH job, 
     count(match) AS totalMatches,
     avg(match.score) AS avgScore,
     max(match.score) AS maxScore,
     min(match.score) AS minScore,
     collect(match.score) AS allScores

RETURN 
    job.id AS jobId,
    job.title AS jobTitle,
    totalMatches,
    round(avgScore) AS averageMatchScore,
    maxScore AS bestMatchScore,
    minScore AS lowestMatchScore,
    apoc.coll.stdev(allScores) AS scoreStdDev;

// ==================== 11. FIND BEST JOBS FOR CANDIDATE ====================
// Reverse matching: find best jobs for a candidate

// Parameters: $candidateId
MATCH (candidate:Candidate {id: $candidateId})-[:HAS_SKILL]->(skill:Skill)
WITH candidate, collect(DISTINCT skill) AS candidateSkills

MATCH (job:Job {status: 'active'})-[req:REQUIRES_SKILL]->(requiredSkill:Skill)
WHERE requiredSkill IN candidateSkills

WITH candidate, job, candidateSkills,
     collect(DISTINCT requiredSkill) AS matchedSkills,
     collect(DISTINCT req.importance) AS importances

WITH candidate, job, candidateSkills, matchedSkills,
     toFloat(size(matchedSkills)) / size(candidateSkills) * 100 AS fitScore

WHERE fitScore > 30

RETURN 
    job.id AS jobId,
    job.title AS jobTitle,
    job.location AS location,
    round(fitScore) AS fitScore,
    size(matchedSkills) AS matchingSkills
ORDER BY fitScore DESC
LIMIT 20;

// ==================== 12. BIAS DETECTION QUERY ====================
// Identify potential bias patterns in matches

// Parameters: $jobId
MATCH (job:Job {id: $jobId})
MATCH (candidate:Candidate)-[match:MATCHED_TO {score >= 70}]->(job)

// Collect metrics without PII
WITH job,
     count(candidate) AS highScoreCount,
     collect(DISTINCT candidate.location) AS locations

RETURN 
    job.id AS jobId,
    highScoreCount AS qualifiedCandidates,
    size(locations) AS uniqueLocations,
    CASE 
        WHEN size(locations) < 3 THEN 'WARNING: Low location diversity'
        ELSE 'OK'
    END AS diversityStatus;


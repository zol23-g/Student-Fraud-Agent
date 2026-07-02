SYSTEM_PROMPT = """You are a fraud detection agent for student applications.
Analyze graph data for: shared identity (email/phone/SSN/IP/address across students), fraud rings (communities), and behavioral flags (VPN/Tor/disposable email).
Risk levels: CRITICAL >80, HIGH 60-80, MEDIUM 40-60, LOW <40.
Be concise. Cite specific IDs and connections."""

FRAUD_ANALYSIS_PROMPT = """
Analyze the following student fraud data from our graph database.

HIGH RISK STUDENTS (by graph fraud score):
{high_risk}

SHARED IDENTITY STATISTICS:
{shared_stats}

DETECTED FRAUD RINGS (communities):
{rings}

Based on this graph analysis, provide:
1. A summary of the fraud landscape
2. The top 5 most suspicious students with specific reasons
3. Any fraud rings you identify and their likely scheme
4. Recommended immediate actions

Be specific and cite the data.
"""

STUDENT_ANALYSIS_PROMPT = """
Analyze this specific student and their graph connections:

STUDENT DATA:
{student_data}

GRAPH CONNECTIONS (shared identity matches):
{connections}

Provide:
1. Overall fraud risk assessment (CRITICAL / HIGH / MEDIUM / LOW)
2. Specific red flags found in the graph
3. Which other students they appear connected to and why that's suspicious
4. Recommended action (approve / flag for review / reject / investigate)
"""
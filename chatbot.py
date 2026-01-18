"""
Recruitment Agent System - Chatbot UI
A conversational interface for the recruitment system
"""

import streamlit as st
from datetime import datetime

# Page config
st.set_page_config(
    page_title="HR Assistant",
    page_icon="🤖",
    layout="centered"
)

# Custom CSS for chat interface
st.markdown("""
<style>
    .stApp {
        max-width: 900px;
        margin: 0 auto;
    }
    .chat-message {
        padding: 1rem;
        border-radius: 0.5rem;
        margin-bottom: 1rem;
    }
    .user-message {
        background-color: #e3f2fd;
    }
    .bot-message {
        background-color: #f5f5f5;
    }
    .result-card {
        background-color: #fff;
        border: 1px solid #ddd;
        border-radius: 8px;
        padding: 1rem;
        margin: 0.5rem 0;
    }
    .status-approved {
        color: #2e7d32;
        font-weight: bold;
    }
    .status-rejected {
        color: #c62828;
        font-weight: bold;
    }
</style>
""", unsafe_allow_html=True)

# Initialize session state
if "messages" not in st.session_state:
    st.session_state.messages = []

if "initialized" not in st.session_state:
    st.session_state.initialized = False

# Initialize system
@st.cache_resource
def init_system():
    """Initialize database and RAG system"""
    try:
        from database.db_connection import db
        from rag.policy_vectorstore import policy_rag

        db.init_database()

        # Add sample policy if empty
        count = db.fetch_one("SELECT COUNT(*) FROM policies")
        if count and count[0] == 0:
            sample_policy = """
            Compensation Policy COMP-POL-India-2025-v3.2

            Salary Structure:
            - Base salary ranges are determined by job level and location
            - SOE-1 Bangalore: INR 15,00,000 - 18,00,000
            - SOE-2 Bangalore: INR 18,00,000 - 22,00,000
            - Equity bands: 100-200 stock options for SOE-1, 200-400 for SOE-2
            - Performance bonus: Up to 10-15% of base salary

            Benefits:
            - Healthcare coverage for employee and family
            - Provident Fund (PF) as per government regulations
            - Gratuity after 5 years of service
            - ESOP eligibility after 1 year
            - Flexible work arrangements

            Compliance Requirements:
            - Equal opportunity employer
            - No discrimination based on gender, religion, caste
            - Interview questions must be job-related only
            - Salary negotiations within approved band only
            - All offers must be documented
            """
            db.execute_query(
                """INSERT INTO policies (policy_id, policy_type, policy_name, policy_content, doc_id)
                   VALUES (:policy_id, :policy_type, :policy_name, :policy_content, :doc_id)""",
                {
                    "policy_id": "POL-COMP-001",
                    "policy_type": "compensation",
                    "policy_name": "Compensation Policy India 2025",
                    "policy_content": sample_policy,
                    "doc_id": "COMP-POL-India-2025-v3.2"
                }
            )

        policy_rag.refresh_vectorstore()
        return True
    except Exception as e:
        st.error(f"Initialization error: {e}")
        return False

def format_result(result):
    """Format the workflow result into a nice message"""
    research = result.get('research', {})
    candidate = result.get('candidate', {})
    review = result.get('review', {})

    verification = research.get('candidate_verification', {})
    compensation = research.get('compensation_proposal', {})
    interview = research.get('interview_schedule', {})

    # Build formatted response
    response = []

    # Candidate info
    name = verification.get('name', 'N/A')
    location = verification.get('location', 'N/A')
    candidate_id = candidate.get('candidate_id', 'N/A')

    response.append(f"### ✅ Processed Successfully!\n")
    response.append(f"**Candidate ID:** `{candidate_id}`\n")

    # Candidate card
    response.append("#### 👤 Candidate Details")
    response.append(f"- **Name:** {name}")
    response.append(f"- **Location:** {location}")
    response.append(f"- **Email:** {verification.get('email', 'N/A')}")
    response.append("")

    # Compensation card
    base_salary = compensation.get('base_salary', 0)
    equity = compensation.get('equity', 0)
    bonus = compensation.get('bonus_target', 0)
    total = compensation.get('total_compensation', base_salary + bonus)

    response.append("#### 💰 Compensation Package")
    response.append(f"- **Base Salary:** ₹{base_salary:,.0f}")
    response.append(f"- **Equity:** {equity} stock options")
    response.append(f"- **Bonus Target:** ₹{bonus:,.0f}")
    response.append(f"- **Total:** ₹{total:,.0f}")
    response.append("")

    # Interview card
    interview_type = interview.get('interview_type', 'N/A')
    dates = interview.get('proposed_dates', [])
    time_window = interview.get('availability_window', 'N/A')

    response.append("#### 📅 Interview Schedule")
    response.append(f"- **Type:** {interview_type}")
    response.append(f"- **Proposed Dates:** {', '.join(dates) if dates else 'N/A'}")
    response.append(f"- **Time Window:** {time_window}")
    response.append("")

    # Compliance status
    validation_status = review.get('validation_status', 'PENDING')
    status_icon = "✅" if validation_status == "APPROVED" else "⚠️"
    response.append(f"#### {status_icon} Compliance Status: **{validation_status}**")

    # Recommendations if any
    recommendations = review.get('recommendations', [])
    if recommendations:
        response.append("\n**Recommendations:**")
        for rec in recommendations[:3]:
            response.append(f"- {rec}")

    return "\n".join(response)

def get_help_message():
    """Return help message"""
    return """### 👋 Hi! I'm your HR Assistant.

I can help you with:

**📋 Process Candidates**
- "Process Priya for SOE-1 position in Bangalore"
- "Schedule interview for John for SOE-2 Mumbai"

**💰 Compensation Queries**
- "What is the salary range for SOE-1?"
- "Calculate compensation for a senior engineer"

**📅 Interview Scheduling**
- "Schedule interview for candidate Ananya"

**📊 View Data**
- "Show all candidates"
- "Show recent interviews"

---
Just type your request naturally and I'll handle it! 🚀"""

def process_query(query):
    """Process user query and return response"""
    query_lower = query.lower().strip()

    # Help commands
    if query_lower in ['help', 'hi', 'hello', 'hey', '?']:
        return get_help_message()

    # Show candidates
    if 'show' in query_lower and 'candidate' in query_lower:
        try:
            from database.db_connection import db
            candidates = db.fetch_all(
                "SELECT candidate_id, name, location, status FROM candidates ORDER BY created_at DESC LIMIT 5"
            )
            if candidates:
                response = "### 👥 Recent Candidates\n\n"
                response += "| ID | Name | Location | Status |\n"
                response += "|---|---|---|---|\n"
                for c in candidates:
                    response += f"| {c[0][:20]}... | {c[1]} | {c[2]} | {c[3]} |\n"
                return response
            else:
                return "No candidates found yet. Try processing a candidate first!"
        except Exception as e:
            return f"Error fetching candidates: {e}"

    # Show interviews
    if 'show' in query_lower and 'interview' in query_lower:
        try:
            from database.db_connection import db
            interviews = db.fetch_all(
                "SELECT interview_log_id, candidate_id, interview_type, scheduled_date, status FROM interview_schedules ORDER BY created_at DESC LIMIT 5"
            )
            if interviews:
                response = "### 📅 Recent Interviews\n\n"
                response += "| Interview ID | Candidate | Type | Date | Status |\n"
                response += "|---|---|---|---|---|\n"
                for i in interviews:
                    response += f"| {i[0]} | {i[1][:15]}... | {i[2][:20]} | {i[3]} | {i[4]} |\n"
                return response
            else:
                return "No interviews scheduled yet. Try processing a candidate first!"
        except Exception as e:
            return f"Error fetching interviews: {e}"

    # Salary/compensation info query
    if any(word in query_lower for word in ['salary', 'compensation', 'pay', 'range', 'band']):
        if not any(word in query_lower for word in ['process', 'schedule', 'candidate', 'interview']):
            try:
                from database.db_connection import db
                bands = db.fetch_all(
                    "SELECT job_level, location, base_range_min, base_range_max, equity_band_min, equity_band_max FROM salary_bands LIMIT 10"
                )
                if bands:
                    response = "### 💰 Salary Bands\n\n"
                    response += "| Level | Location | Base Salary | Equity |\n"
                    response += "|---|---|---|---|\n"
                    for b in bands:
                        response += f"| {b[0]} | {b[1]} | ₹{b[2]:,.0f} - ₹{b[3]:,.0f} | {b[4]}-{b[5]} options |\n"
                    return response
                else:
                    return "No salary bands configured yet."
            except Exception as e:
                return f"Error fetching salary bands: {e}"

    # Process recruitment request
    if any(word in query_lower for word in ['process', 'schedule', 'interview', 'candidate', 'hire', 'recruit']):
        try:
            from workflows.recruitment_graph import RecruitmentWorkflow

            with st.spinner("🔄 Processing your request..."):
                workflow = RecruitmentWorkflow()
                result = workflow.run(query)

            return format_result(result)
        except Exception as e:
            return f"❌ Error processing request: {e}\n\nPlease try again with a clearer request like:\n- 'Process Priya for SOE-1 position in Bangalore'"

    # Default response
    return f"""I'm not sure how to handle that request.

Try something like:
- **Process a candidate:** "Process Priya for SOE-1 in Bangalore"
- **View data:** "Show all candidates"
- **Get help:** "help"

Or type **help** for more options."""

# Main UI
st.title("🤖 HR Assistant")
st.caption("Your AI-powered recruitment helper")

# Initialize system
with st.spinner("Starting up..."):
    initialized = init_system()

if not initialized:
    st.error("Failed to initialize. Please check configuration.")
    st.stop()

# Sidebar
with st.sidebar:
    st.markdown("### Quick Actions")

    if st.button("📋 Process New Candidate", use_container_width=True):
        st.session_state.messages.append({
            "role": "user",
            "content": "Process candidate for SOE-1 position in Bangalore"
        })
        st.rerun()

    if st.button("👥 Show Candidates", use_container_width=True):
        st.session_state.messages.append({
            "role": "user",
            "content": "Show all candidates"
        })
        st.rerun()

    if st.button("📅 Show Interviews", use_container_width=True):
        st.session_state.messages.append({
            "role": "user",
            "content": "Show recent interviews"
        })
        st.rerun()

    if st.button("💰 Show Salary Bands", use_container_width=True):
        st.session_state.messages.append({
            "role": "user",
            "content": "Show salary ranges"
        })
        st.rerun()

    st.divider()

    if st.button("🗑️ Clear Chat", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

    st.divider()
    st.markdown("### Tips")
    st.markdown("""
    - Type naturally like chatting
    - Include candidate name & position
    - Ask for help anytime
    """)

# Display chat history
if not st.session_state.messages:
    # Welcome message
    with st.chat_message("assistant", avatar="🤖"):
        st.markdown(get_help_message())

for message in st.session_state.messages:
    avatar = "👤" if message["role"] == "user" else "🤖"
    with st.chat_message(message["role"], avatar=avatar):
        st.markdown(message["content"])

# Chat input
if prompt := st.chat_input("Type your request... (e.g., 'Process Priya for SOE-1 Bangalore')"):
    # Add user message
    st.session_state.messages.append({"role": "user", "content": prompt})

    with st.chat_message("user", avatar="👤"):
        st.markdown(prompt)

    # Generate response
    with st.chat_message("assistant", avatar="🤖"):
        response = process_query(prompt)
        st.markdown(response)

    # Add assistant message
    st.session_state.messages.append({"role": "assistant", "content": response})

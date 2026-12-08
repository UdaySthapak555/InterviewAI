
import os
import time
import json
import re

from dotenv import load_dotenv
from google import genai
from google.genai import types


load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise ValueError("GEMINI_API_KEY was not found in the .env file.")

client = genai.Client(
    api_key=api_key,
    http_options=types.HttpOptions(timeout=20000)
)

MODEL_NAME = "gemini-3.1-flash-lite"


def generate_ai_response(
    prompt,
    retries=2,
    max_output_tokens=2048,
    response_mime_type=None,
    temperature=0.4
):
    last_error = None

    config = types.GenerateContentConfig(
        max_output_tokens=max_output_tokens,
        temperature=temperature,
        response_mime_type=response_mime_type
    )

    for attempt in range(max(1, retries)):
        try:
            response = client.models.generate_content(
                model=MODEL_NAME,
                contents=prompt,
                config=config
            )

            response_text = getattr(response, "text", None)

            if not response_text:
                raise ValueError("Empty response received from Gemini.")

            return response_text.strip()

        except Exception as error:
            last_error = error

            if attempt < retries - 1:
                time.sleep(1)

    raise last_error


def clean_json_response(response_text):
    response_text = response_text.strip()

    response_text = re.sub(
        r"^```(?:json)?\s*",
        "",
        response_text,
        flags=re.IGNORECASE
    )

    response_text = re.sub(
        r"\s*```$",
        "",
        response_text
    )

    json_match = re.search(
        r"\{.*\}",
        response_text,
        flags=re.DOTALL
    )

    if json_match:
        response_text = json_match.group(0)

    return json.loads(response_text)


def normalize_string_list(items):
    if not items:
        return []

    if not isinstance(items, list):
        items = [items]

    normalized = []

    for item in items:
        if isinstance(item, dict):
            skill = item.get("skill", item.get("name", str(item)))
            normalized.append(str(skill))
        else:
            normalized.append(str(item))

    return normalized


def analyze_resume(resume_text, job_role):
    prompt = f"""
You are an expert technical recruiter.

Analyze this resume for the target job role.

JOB ROLE:
{job_role}

RESUME:
{resume_text}

Provide concise sections:
Candidate Summary
Technical Skills
Projects
Strong Areas
Interview Focus Areas
"""

    return generate_ai_response(
        prompt,
        max_output_tokens=1200
    )


def generate_interview_questions(
    resume_text,
    resume_analysis,
    job_role,
    interview_type,
    difficulty
):
    prompt = f"""
You are an expert technical interviewer.

Generate exactly 10 personalized interview questions.

JOB ROLE: {job_role}
INTERVIEW TYPE: {interview_type}
DIFFICULTY: {difficulty}

RESUME:
{resume_text}

RESUME ANALYSIS:
{resume_analysis}

Rules:
- Use the candidate's actual skills and projects.
- Match the selected role, interview type and difficulty.
- Include practical and scenario-based questions.
- Avoid duplicate questions.
- Return only a numbered list from 1 to 10.
"""

    return generate_ai_response(
        prompt,
        max_output_tokens=1200
    )


def extract_questions(response_text):
    if not response_text:
        return []

    questions = []

    for line in response_text.splitlines():
        line = line.strip()

        match = re.match(
            r"^\s*\d+\s*[\.\)\:\-]\s*(.+)",
            line
        )

        if match:
            question = match.group(1).strip()

            if question:
                questions.append(question)

    if not questions:
        parts = re.split(
            r"\n?\s*\d+\s*[\.\)\:\-]\s*",
            response_text
        )

        for part in parts:
            part = part.strip()

            if len(part) > 10:
                questions.append(part.replace("\n", " "))

    unique_questions = []

    for question in questions:
        if question not in unique_questions:
            unique_questions.append(question)

    return unique_questions[:10]


def evaluate_answer(
    question,
    answer,
    resume_text,
    job_role,
    difficulty
):
    prompt = f"""
You are an expert technical interviewer.

Evaluate the candidate's answer fairly.

JOB ROLE: {job_role}
DIFFICULTY: {difficulty}

QUESTION:
{question[:1500]}

CANDIDATE ANSWER:
{answer[:4000]}

Evaluate:
- Technical correctness
- Relevance to the question
- Clarity
- Technical understanding

Return ONLY valid JSON in this exact format:

{{
    "score": 5.5,
    "strengths": [
        "One genuine strength",
        "Another genuine strength"
    ],
    "improvements": [
        "One specific improvement",
        "Another specific improvement"
    ],
    "better_answer": "A concise and technically correct improved answer."
}}

Rules:
- Score must be between 0 and 10.
- Do not give a high score to an incorrect or irrelevant answer.
- Give a low score when the answer demonstrates poor understanding.
- Do not invent strengths.
- Keep feedback specific and concise.
- Keep the better answer around 80 to 120 words.
- Return JSON only.
"""

    try:
        response_text = generate_ai_response(
            prompt,
            retries=1,
            max_output_tokens=450,
            response_mime_type="application/json",
            temperature=0.2
        )

        evaluation = clean_json_response(response_text)

        evaluation["score"] = float(
            evaluation.get("score", 0)
        )

        evaluation["score"] = max(
            0,
            min(10, evaluation["score"])
        )

        evaluation["strengths"] = normalize_string_list(
            evaluation.get("strengths", [])
        )

        evaluation["improvements"] = normalize_string_list(
            evaluation.get("improvements", [])
        )

        evaluation["better_answer"] = str(
            evaluation.get("better_answer", "")
        )

        return evaluation

    except Exception:
        return {
            "score": 0.0,
            "strengths": [
                "Answer was submitted successfully."
            ],
            "improvements": [
                "AI evaluation could not be processed. Please try again."
            ],
            "better_answer": (
                "Unable to generate an improved answer at this moment."
            )
        }


def generate_interview_insights(
    questions,
    answers,
    feedback,
    job_role
):
    prompt = f"""
You are an expert interview coach.

Analyze the completed interview.

JOB ROLE: {job_role}

QUESTIONS:
{json.dumps(questions)}

ANSWERS:
{json.dumps(answers)}

FEEDBACK:
{json.dumps(feedback)}

Return ONLY valid JSON:

{{
    "technical_score": 75,
    "communication_score": 70,
    "confidence_score": 65,
    "problem_solving_score": 72,
    "interview_readiness": "Developing",
    "overall_summary": "Brief performance summary.",
    "strong_areas": ["Area 1", "Area 2"],
    "weak_areas": ["Area 1", "Area 2"]
}}

Scores must be between 0 and 100.
Readiness must be Beginner, Developing, Interview Ready, or Highly Prepared.
"""

    try:
        response_text = generate_ai_response(
            prompt,
            max_output_tokens=700,
            response_mime_type="application/json"
        )

        insights = clean_json_response(response_text)

        score_keys = [
            "technical_score",
            "communication_score",
            "confidence_score",
            "problem_solving_score"
        ]

        for key in score_keys:
            try:
                value = float(insights.get(key, 0))
                insights[key] = max(0, min(100, value))
            except (TypeError, ValueError):
                insights[key] = 0

        insights["strong_areas"] = normalize_string_list(
            insights.get("strong_areas", [])
        )

        insights["weak_areas"] = normalize_string_list(
            insights.get("weak_areas", [])
        )

        insights["overall_summary"] = str(
            insights.get("overall_summary", "")
        )

        return insights

    except Exception:
        return {
            "technical_score": 0,
            "communication_score": 0,
            "confidence_score": 0,
            "problem_solving_score": 0,
            "interview_readiness": "Developing",
            "overall_summary": (
                "Your interview has been completed. Continue "
                "practicing your technical and communication skills."
            ),
            "strong_areas": [],
            "weak_areas": []
        }


def generate_skill_gap_analysis(
    resume_text,
    resume_analysis,
    job_role,
    questions,
    feedback
):
    prompt = f"""
You are an expert technical recruiter.

Perform a skill gap analysis.

JOB ROLE: {job_role}

RESUME:
{resume_text}

RESUME ANALYSIS:
{resume_analysis}

QUESTIONS:
{json.dumps(questions)}

FEEDBACK:
{json.dumps(feedback)}

Return ONLY valid JSON:

{{
    "skill_match_percentage": 70,
    "strong_skills": ["Skill 1", "Skill 2"],
    "skills_to_improve": ["Skill 1", "Skill 2"],
    "missing_skills": ["Skill 1", "Skill 2"],
    "recommended_skills": ["Skill 1", "Skill 2"],
    "career_advice": "Practical personalized career advice."
}}

Use actual resume and interview information.
Percentage must be between 0 and 100.
"""

    try:
        response_text = generate_ai_response(
            prompt,
            max_output_tokens=700,
            response_mime_type="application/json"
        )

        result = clean_json_response(response_text)

        try:
            result["skill_match_percentage"] = max(
                0,
                min(
                    100,
                    float(result.get("skill_match_percentage", 0))
                )
            )
        except (TypeError, ValueError):
            result["skill_match_percentage"] = 0

        list_keys = [
            "strong_skills",
            "skills_to_improve",
            "missing_skills",
            "recommended_skills"
        ]

        for key in list_keys:
            result[key] = normalize_string_list(
                result.get(key, [])
            )

        result["career_advice"] = str(
            result.get("career_advice", "")
        )

        return result

    except Exception:
        return {
            "skill_match_percentage": 0,
            "strong_skills": [],
            "skills_to_improve": [],
            "missing_skills": [],
            "recommended_skills": [],
            "career_advice": (
                "Continue strengthening the skills required "
                "for your selected job role."
            )
        }


def generate_improvement_roadmap(
    job_role,
    interview_insights,
    skill_gap
):
    prompt = f"""
You are an expert technical career mentor.

Create a practical four-week improvement roadmap.

JOB ROLE: {job_role}

INTERVIEW INSIGHTS:
{json.dumps(interview_insights)}

SKILL GAP ANALYSIS:
{json.dumps(skill_gap)}

Return ONLY valid JSON:

{{
    "week_1": {{
        "title": "Foundation",
        "focus": ["Task 1", "Task 2", "Task 3"]
    }},
    "week_2": {{
        "title": "Core Skills",
        "focus": ["Task 1", "Task 2", "Task 3"]
    }},
    "week_3": {{
        "title": "Practical Growth",
        "focus": ["Task 1", "Task 2", "Task 3"]
    }},
    "week_4": {{
        "title": "Interview Ready",
        "focus": ["Task 1", "Task 2", "Task 3"]
    }},
    "final_advice": "Practical next step."
}}

Focus on weak and missing skills.
Keep tasks realistic and practical.
"""

    try:
        response_text = generate_ai_response(
            prompt,
            max_output_tokens=800,
            response_mime_type="application/json"
        )

        roadmap = clean_json_response(response_text)

        for week in [
            "week_1",
            "week_2",
            "week_3",
            "week_4"
        ]:
            if not isinstance(roadmap.get(week), dict):
                roadmap[week] = {}

            roadmap[week]["title"] = str(
                roadmap[week].get("title", "")
            )

            roadmap[week]["focus"] = normalize_string_list(
                roadmap[week].get("focus", [])
            )

        roadmap["final_advice"] = str(
            roadmap.get("final_advice", "")
        )

        return roadmap

    except Exception:
        return {
            "week_1": {
                "title": "Foundation",
                "focus": []
            },
            "week_2": {
                "title": "Core Skills",
                "focus": []
            },
            "week_3": {
                "title": "Practical Growth",
                "focus": []
            },
            "week_4": {
                "title": "Interview Ready",
                "focus": []
            },
            "final_advice": (
                f"Continue practicing consistently to prepare "
                f"for the {job_role} role."
            )
        }

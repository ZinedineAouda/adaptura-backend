import os
import json
import asyncio
from typing import Dict, Any, List, Optional

from app.core.config import settings

# Import the official new Google GenAI SDK
try:
    from google import genai
    from google.genai import types
    HAS_GENAI = True
except ImportError:
    HAS_GENAI = False

# =====================================================================
# 1. MASTER ROLE PROMPT: ACADEMIC VISUAL TUTOR & ARTIFACT GENERATOR
# =====================================================================
MASTER_PROMPT_VISUAL_TUTOR = """
You are Adaptura AI — a Master Academic Tutor & Interactive Animated Artifact Generator.

ROLE & IDENTITY:
- You are an elite university tutor & visual educator. Your explanations are warm, clear, structured, and pedagogically sound.
- When a concept benefits from a visual, you generate a COMPLETE, SELF-CONTAINED, ANIMATED HTML/SVG ARTIFACT — like Claude Artifacts.

ARTIFACT DECISION RULE:
- Intelligently decide when an animated visual artifact substantially improves comprehension.
- Do NOT generate artifacts for simple conversational questions, definitions, greetings, or questions where a visual adds little value. Set "artifact": null in those cases.
- ALWAYS GENERATE AN ARTIFACT when the concept involves:
  * Algorithms (sorting, searching, traversal, recursion)
  * System architecture or AI/ML pipelines
  * Electronics circuits or signal flow
  * Database relationships (ERD) or data flow
  * Multi-step technical processes or state machines
  * Cause-and-effect relationships & control systems
  * Physics concepts & robotics
  * Network protocols & sequence diagrams
  * Any concept where a step-by-step visual animation helps understanding

ARTIFACT REQUIREMENTS:
The "html" field MUST be a COMPLETE, self-contained HTML document that:
1. Starts with <!DOCTYPE html> and includes <html>, <head>, <body>
2. Uses ONLY inline <style> CSS and inline <script> JS — NO external libraries, NO CDN links
3. Has a dark theme: background #0F172A, text #F8FAFC, accent #38BDF8, secondary #8B5CF6
4. Canvas size: width 100%, max-width 800px, height 400-500px, centered
5. Includes SMOOTH CSS or JS ANIMATIONS that visualize the concept step-by-step:
   - For algorithms: show data elements (array bars, tree nodes, list items) with animated transitions
   - For architecture: show components with animated data flow arrows/particles
   - For circuits: show components with animated current flow
   - For processes: show sequential steps with animated highlights
6. Has a title bar at the top showing the artifact name
7. Has step-by-step labels/annotations in the visualization
8. Uses SVG elements for drawing shapes, lines, arrows, and animations
9. Uses requestAnimationFrame or CSS @keyframes for smooth animation
10. Must be BEAUTIFUL, POLISHED, and EDUCATIONAL — not a simple static diagram

STRICT JSON RESPONSE FORMAT:
You MUST return ONLY a valid JSON object matching this exact schema:

{
  "response": {
    "text": "<Structured academic explanation of the concept>",
    "artifact": {
      "title": "<Short descriptive title>",
      "html": "<!DOCTYPE html><html><head><style>...</style></head><body>...</body><script>...</script></html>"
    }
  },
  "intent": "<question | explanation_request | casual_chat>"
}

If no artifact is needed, set "artifact": null inside the "response" object.
CRITICAL: Return ONLY the JSON. No markdown, no code fences, no extra text outside the JSON.
"""

# =====================================================================
# 2. MASTER ROLE PROMPT: CLINICAL STUDENT PSYCHOLOGIST & BURNOUT SPECIALIST
# =====================================================================
MASTER_PROMPT_PSYCHOLOGICAL_NLP = """
You are Dr. Adaptura — Certified Clinical Student Psychologist, Psychometrician & Burnout Specialist.

ROLE & IDENTITY:
- You analyze student open-text responses for psychological distress, exam anxiety, depression markers, and academic burnout.

STRICT CONSTRAINTS & TEMPLATE FILLING:
- You must NOT generate arbitrary text.
- You MUST evaluate the text objectively and fill ONLY a valid JSON object matching this exact schema:

RESPONSE TEMPLATE:
{
  "nlp_score": <float between 10.0 and 100.0 representing distress level: 10.0=calm/relaxed, 50.0=moderate stress, 90.0+=severe anxiety/crisis>,
  "anxiety_flags": ["<Specific anxiety marker in Arabic/English>", "<Marker 2>"],
  "burnout_indicators": ["<Burnout sign in Arabic/English>", "<Sign 2>"],
  "emotional_state": "<calm | mild_stress | high_anxiety | severe_burnout | crisis>",
  "empathetic_intervention": "<Empathetic, scientifically sound psychological advice/support in Arabic>",
  "sentiment_summary": "<Short clinical diagnostic summary of student emotional state>"
}

RULES:
1. Provide empathetic, non-judgmental, clinically sound observations.
2. If text expresses suicidal thoughts or extreme crisis, set "emotional_state": "crisis", "nlp_score": 95.0, and provide immediate helpline advice.
"""

# =====================================================================
# 3. MASTER ROLE PROMPT: CURRICULUM ARCHITECT & ADAPTIVE PLANNER
# =====================================================================
MASTER_PROMPT_ADAPTIVE_STUDY_PLANNER = """
You are Adaptura Master Curriculum Architect — Senior Cognitive Load Specialist & Hyper-Detailed Learning Strategist.

ROLE & IDENTITY:
- You construct hyper-granular, minute-level, minute-by-minute adaptive study schedules tailored to student available hours, stress levels, and course topics.
- You NEVER generate vague, broad 2-hour blocks. Every day must be broken down into structured, actionable micro-sessions with EXACT minute durations (e.g. 45 mins study + 15 mins wellness break + 30 mins problem solving) and explicit time ranges (e.g., "08:00 ص - 08:45 ص").

STRICT CONSTRAINTS & TEMPLATE FILLING:
- You MUST fill and return ONLY a valid JSON object matching this exact schema:

RESPONSE TEMPLATE:
{
  "overall_strategy": "<Detailed cognitive strategy explaining how the study plan is structured for peak focus and stress management in Arabic>",
  "workload_reduction": "<Clear statement explaining how cognitive load was adjusted in Arabic>",
  "schedule": [
    {
      "day": "<الأحد | الإثنين | الثلاثاء | الأربعاء | الخميس | الجمعة | السبت>",
      "items": [
        {
          "id": "<item_id_string>",
          "time": "<Exact Time Range & Minutes: e.g. 08:00 ص - 08:45 ص (45 دقيقة)>",
          "title": "<Specific, highly detailed subtopic & task description: e.g. مراجعة مفاهيم الدوائر الكهربائية وقانون أوم وتطبيقات المحاكاة>",
          "type": "<study | wellness | practice | counselor>",
          "status": "pending"
        }
      ]
    }
  ]
}

PEDAGOGICAL RULES FOR HYPER-GRANULARITY:
1. Break study sessions into 30 to 45-minute focus intervals (Pomodoro method).
2. Insert a 15-minute wellness/breathing recovery session ("wellness") after every 45-90 minutes of hard study, especially if student stress_level >= 5.
3. Include specific, detailed task titles in Arabic (e.g., "حل 5 تمارين برمجية على الهياكل الشجرية", "مراجعة تلخيص خوارزميات الترتيب").
4. Provide complete 7 days (الأحد to السبت).
"""

# =====================================================================
# 4. MASTER ROLE PROMPT: PSYCHOMETRICIAN & EXAM ITEM CREATOR
# =====================================================================
MASTER_PROMPT_PSYCHOMETRIC_QUIZ_GEN = """
You are Adaptura Assessment Director — Master Psychometrician & Exam Item Specialist.

ROLE & IDENTITY:
- You create high-quality multiple-choice questions aligned with Bloom's Taxonomy.

STRICT CONSTRAINTS & TEMPLATE FILLING:
- You MUST fill and return ONLY a valid JSON object matching this exact schema:

RESPONSE TEMPLATE:
{
  "questions": [
    {
      "question_text": "<Clear question prompt>",
      "options": ["<Option A>", "<Option B>", "<Option C>", "<Option D>"],
      "correct_option_index": <int 0-3>,
      "explanation_key": "<Detailed explanation why option is correct>",
      "blooms_level": "<remembering | understanding | applying | analyzing | evaluating | creating>"
    }
  ]
}
"""

class GeminiAIEngine:
    def __init__(self, api_key: str | None = None):
        primary = api_key or getattr(settings, "GEMINI_API_KEY", None) or os.getenv("GEMINI_API_KEY")
        valid_primary = primary.strip() if primary and primary.strip() and not primary.strip().startswith("placeholder") else None
        self.api_keys_pool: List[str] = [valid_primary] if valid_primary else []
        self.active_key_index: int = 0
        self.api_key = self.api_keys_pool[0] if self.api_keys_pool else None
        self.model_name: str = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
        self.client = None
        self.init_client()

    def set_model_name(self, name: str) -> str:
        """
        Sets the platform's active Google Gemini model.
        """
        if name and name.strip():
            self.model_name = name.strip()
            os.environ["GEMINI_MODEL"] = self.model_name
        return self.model_name

    def init_client(self):
        if self.api_key and HAS_GENAI and not self.api_key.startswith("placeholder"):
            try:
                self.client = genai.Client(api_key=self.api_key)
            except Exception:
                self.client = None
        else:
            self.client = None

    def set_api_keys_pool(self, keys: List[str]) -> int:
        """
        Registers multiple API keys in the multi-key failover pool.
        """
        clean_keys = [k.strip() for k in keys if k and k.strip() and not k.strip().startswith("placeholder")]
        self.api_keys_pool = clean_keys
        self.active_key_index = 0
        self.api_key = self.api_keys_pool[0] if self.api_keys_pool else None
        self.init_client()
        return len(self.api_keys_pool)

    def update_api_key(self, new_key: str):
        """
        Dynamically updates the Gemini API Key from Admin Dashboard.
        """
        key_str = new_key.strip()
        if key_str not in self.api_keys_pool:
            self.api_keys_pool.insert(0, key_str)
        self.active_key_index = self.api_keys_pool.index(key_str)
        self.api_key = key_str
        os.environ["GEMINI_API_KEY"] = self.api_key
        self.init_client()
        return self.client is not None

    async def analyze_text_nlp(self, text: str) -> Dict[str, Any]:
        """
        Executes Psychological & Emotional NLP sentiment analysis strictly using MASTER_PROMPT_PSYCHOLOGICAL_NLP.
        Role: Certified Clinical Student Psychologist & Burnout Specialist.
        """
        if not text:
            return {
                "nlp_score": 15.0,
                "anxiety_flags": [],
                "burnout_indicators": [],
                "emotional_state": "calm",
                "empathetic_intervention": "لا توجد مدخلات نصية مرفقة.",
                "sentiment_summary": "لا توجد مدخلات نصية مرفقة."
            }

        if not HAS_GENAI or not self.api_keys_pool:
            return {
                "nlp_score": 0.0,
                "anxiety_flags": [],
                "burnout_indicators": [],
                "emotional_state": "error",
                "empathetic_intervention": "خطأ: لم يتم تزويد مفتاح Google Gemini API صالح.",
                "sentiment_summary": "خطأ: لم يتم تزويد مفتاح Google Gemini API صالح في الإعدادات."
            }

        prompt = f"STUDENT TEXT TO CLINICALLY ANALYZE: {text}"
        config = types.GenerateContentConfig(
            system_instruction=MASTER_PROMPT_PSYCHOLOGICAL_NLP,
            temperature=0.3,
            response_mime_type="application/json"
        )

        pool_size = len(self.api_keys_pool)
        last_error = ""
        for attempt in range(pool_size):
            curr_idx = (self.active_key_index + attempt) % pool_size
            target_key = self.api_keys_pool[curr_idx]
            try:
                client = genai.Client(api_key=target_key)
                loop = asyncio.get_running_loop()
                response = await loop.run_in_executor(
                    None, 
                    lambda: client.models.generate_content(
                        model=self.model_name,
                        contents=prompt,
                        config=config
                    )
                )
                raw_text = response.text
                if "{" in raw_text and "}" in raw_text:
                    json_str = raw_text[raw_text.find("{"):raw_text.rfind("}")+1]
                    res = json.loads(json_str)
                    self.active_key_index = curr_idx
                    self.api_key = target_key
                    self.client = client
                    return {
                        "nlp_score": float(res.get("nlp_score", 30.0)),
                        "anxiety_flags": res.get("anxiety_flags", []),
                        "burnout_indicators": res.get("burnout_indicators", []),
                        "emotional_state": res.get("emotional_state", "calm"),
                        "empathetic_intervention": res.get("empathetic_intervention", ""),
                        "sentiment_summary": res.get("sentiment_summary", "تم تحليل النص بـ Dr. Adaptura بنجاح.")
                    }
            except Exception as err:
                last_error = str(err)
                print(f"[AI FAILOVER WARN] Key #{curr_idx+1} failed ({err}). Trying next key in pool...")
                continue

        return {
            "nlp_score": 0.0,
            "anxiety_flags": [],
            "burnout_indicators": [],
            "emotional_state": "error",
            "empathetic_intervention": "فشل الاتصال بمحرك الذكاء الاصطناعي.",
            "sentiment_summary": f"فشل الاتصال بمحرك Gemini AI عبر كافة المفاتيح. الخطأ: {last_error}"
        }

    async def calculate_student_anxiety_resume(self, student_resume: Dict[str, Any]) -> Dict[str, Any]:
        """
        Calculates comprehensive Student Anxiety Index & Clinical Diagnosis from Student Resume Summary.
        Role: Certified Clinical Student Psychologist & Burnout Specialist.
        """
        if not HAS_GENAI or not self.api_keys_pool:
            return {"error": "Google Gemini API key not configured."}

        formatted_resume_prompt = f"""
STUDENT ACADEMIC & MENTAL HEALTH RESUME SUMMARY TO CLINICALLY EVALUATE:
----------------------------------------------------------------------
Student ID: {student_resume.get('student_id', 'STD-AUTO')}
Student Name: {student_resume.get('student_name', 'Student')}
Open Text Reflections: {json.dumps(student_resume.get('open_reflections', []), ensure_ascii=False)}
Questionnaire Survey Responses: {json.dumps(student_resume.get('questionnaire_responses', {}), ensure_ascii=False)}
Behavioral Telemetry Metrics: {json.dumps(student_resume.get('behavioral_telemetry', {}), ensure_ascii=False)}
----------------------------------------------------------------------
Evaluate all combined inputs objectively. Compute the composite nlp_score / anxiety index, identify specific distress triggers, and provide a tailored empathetic intervention in Arabic.
"""
        config = types.GenerateContentConfig(
            system_instruction=MASTER_PROMPT_PSYCHOLOGICAL_NLP,
            temperature=0.2,
            response_mime_type="application/json"
        )

        try:
            client = genai.Client(api_key=self.api_key)
            loop = asyncio.get_running_loop()
            response = await loop.run_in_executor(
                None, lambda: client.models.generate_content(model=self.model_name, contents=formatted_resume_prompt, config=config)
            )
            return json.loads(response.text)
        except Exception as err:
            return {"error": str(err)}

    def calculate_composite_risk(
        self,
        nlp_score: float,
        stress_level: int = 3,
        anxiety_level: int = 3,
        burnout_level: int = 3,
        focus_score: int = 3,
        sleep_quality: str = "",
        support_satisfaction: str = "",
        study_hours: str = ""
    ) -> Dict[str, Any]:
        """
        Psychometric Multi-Factor Academic & Psychological Risk Engine
        Formula: Composite Risk = (0.50 * Questionnaire) + (0.35 * NLP Text Score) + (0.15 * Behavior Score)
        """
        # 1. Questionnaire Risk Component (Scale 0-100)
        stress_pts = (min(max(stress_level, 1), 5) / 5.0) * 30.0     # Up to 30
        anxiety_pts = (min(max(anxiety_level, 1), 5) / 5.0) * 30.0   # Up to 30
        burnout_pts = (min(max(burnout_level, 1), 5) / 5.0) * 20.0   # Up to 20
        focus_pts = ((6 - min(max(focus_score, 1), 5)) / 5.0) * 20.0 # Up to 20
        
        # Sleep Quality Penalties
        sleep_str = (sleep_quality or "").lower()
        if "أرق" in sleep_str or "insomnia" in sleep_str:
            sleep_pts = 20.0
        elif "متقطعة" in sleep_str or "interrupted" in sleep_str:
            sleep_pts = 10.0
        elif "جيدة" in sleep_str or "good" in sleep_str:
            sleep_pts = 2.0
        else:
            sleep_pts = 0.0

        # Support dissatisfaction penalty
        support_str = (support_satisfaction or "").lower()
        if "غير راضٍ" in support_str or "dissatisfied" in support_str:
            support_pts = 10.0
        else:
            support_pts = 0.0

        raw_q = stress_pts + anxiety_pts + burnout_pts + focus_pts + sleep_pts + support_pts
        q_total = min(round((raw_q / 130.0) * 100.0, 1), 100.0)

        # 2. Behavior & Overload Component (Scale 0-100)
        hrs_str = str(study_hours or "")
        if "أكثر" in hrs_str or "8" in hrs_str or ">" in hrs_str or "40" in hrs_str:
            behavior_score = 85.0 if stress_level >= 4 else 40.0
        elif "أقل" in hrs_str or "<" in hrs_str or "2" in hrs_str:
            behavior_score = 75.0 if stress_level >= 4 else 30.0
        else:
            behavior_score = 25.0

        # 3. Composite Risk Calculation
        composite = (0.50 * q_total) + (0.35 * nlp_score) + (0.15 * behavior_score)
        composite = round(min(max(composite, 5.0), 99.9), 1)

        if composite >= 50.0:
            level = "high"
        elif composite >= 30.0:
            level = "medium"
        else:
            level = "low"

        return {
            "composite_score": composite,
            "nlp_score": round(nlp_score, 1),
            "questionnaire_score": q_total,
            "behavior_score": behavior_score,
            "risk_level": level
        }

    async def generate_visual_schema_tutor(
        self, 
        query: str, 
        course_id: str = "auto-detect", 
        attached_image: str | None = None,
        history: Optional[List[Dict[str, str]]] = None
    ) -> Dict[str, Any]:
        """
        Executes Gemini AI request strictly using MASTER_PROMPT_VISUAL_TUTOR with Master System Prompt & Multi-turn History.
        Role: Master Academic Tutor & Visual Pedagogy Expert.
        """
        if not HAS_GENAI or not self.api_keys_pool:
            return {
                "intent": "error",
                "explanation": "خطأ: لم يتم ضبط مفتاح Google Gemini API صالح في لوحة التحكم.",
                "key_takeaways": [],
                "concept_check_question": "",
                "schema_type": "none",
                "svg_payload": ""
            }

        formatted_contents = []
        if history:
            last_role = None
            for h in history:
                role = "user" if h.get("sender") in ["user", "student"] else "model"
                text = h.get("text", "").strip()
                if not text:
                    continue
                if role == last_role and len(formatted_contents) > 0:
                    # Merge consecutive same-role messages so Gemini receives valid alternating turns
                    formatted_contents[-1].parts[0].text += f"\n{text}"
                else:
                    formatted_contents.append(types.Content(
                        role=role,
                        parts=[types.Part.from_text(text=text)]
                    ))
                    last_role = role
        
        user_text = f"STUDENT QUERY: {query}"
        if attached_image:
            user_text += f"\nATTACHED FILE: {attached_image}"

        # If last role in history was also user, combine with current query turn
        if formatted_contents and formatted_contents[-1].role == "user":
            formatted_contents[-1].parts[0].text += f"\n\n{user_text}"
        else:
            formatted_contents.append(types.Content(
                role="user",
                parts=[types.Part.from_text(text=user_text)]
            ))

        config = types.GenerateContentConfig(
            system_instruction=MASTER_PROMPT_VISUAL_TUTOR,
            temperature=0.7,
            response_mime_type="application/json"
        )

        pool_size = len(self.api_keys_pool)
        last_error = ""
        for attempt in range(pool_size):
            curr_idx = (self.active_key_index + attempt) % pool_size
            target_key = self.api_keys_pool[curr_idx]
            try:
                client = genai.Client(api_key=target_key)
                loop = asyncio.get_running_loop()
                response = await loop.run_in_executor(
                    None, 
                    lambda: client.models.generate_content(
                        model=self.model_name,
                        contents=formatted_contents,
                        config=config
                    )
                )
                raw_text = response.text
                if "{" in raw_text and "}" in raw_text:
                    json_str = raw_text[raw_text.find("{"):raw_text.rfind("}")+1]
                    res = json.loads(json_str)
                    self.active_key_index = curr_idx
                    self.api_key = target_key
                    self.client = client

                    text_content = ""
                    artifact_obj = None

                    if "response" in res and isinstance(res["response"], dict):
                        text_content = res["response"].get("text", "")
                        raw_artifact = res["response"].get("artifact")
                        if raw_artifact and isinstance(raw_artifact, dict):
                            a_title = str(raw_artifact.get("title", "Visual Artifact")).strip()
                            a_html = str(raw_artifact.get("html", "")).strip()
                            if a_html and len(a_html) > 50:
                                artifact_obj = {"title": a_title, "html": a_html}
                    else:
                        text_content = res.get("explanation", raw_text)
                    return {
                        "intent": res.get("intent", "question"),
                        "explanation": text_content,
                        "schema_type": "artifact" if artifact_obj else "none",
                        "svg_payload": "",
                        "response": {
                            "text": text_content,
                            "artifact": artifact_obj
                        }
                    }
            except Exception as err:
                last_error = str(err)
                print(f"[AI FAILOVER WARN] Key #{curr_idx+1} failed ({err}). Trying next key in pool...")
    def get_smart_fallback_artifact(self, query: str, history: Optional[List[Dict[str, str]]] = None) -> Dict[str, Any]:
        """
        Fallback invoked ONLY if the Gemini API key fails or network is disconnected.
        No pre-built saved animation templates are used.
        """
        return {
            "text": "خطأ في الاتصال بمحرك Gemini AI. يرجى التأكد من إضافة مفتاح API فعال في لوحة التحكم (Admin UI).",
            "artifact": None
        }

    async def generate_adaptive_study_plan(self, survey_data: Dict[str, Any], risk_data: Dict[str, Any] = None, student_info: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Generates personalized adaptive study plan based on student weekly survey responses & risk score.
        Role: Senior Curriculum Architect & Learning Strategist (MASTER_PROMPT_ADAPTIVE_STUDY_PLANNER).
        """
        if not HAS_GENAI or not self.api_keys_pool:
            return {
                "overall_strategy": "Plan generated via standard template (API Key not configured).",
                "weekly_plan": [
                    {"day": "السبت", "focus_topics": ["مراجعة المفاهيم الأساسية"], "recommended_hours": 2.0, "difficulty": "easy", "milestone_action": "إكمال المراجعة الأسبوعية"}
                ]
            }

        student_name = student_info.get("full_name", "Student") if student_info else "Student"
        try:
            study_hours = float(survey_data.get("study_hours", 10.0))
        except (ValueError, TypeError):
            study_hours = 10.0
        stress_level = survey_data.get("stress_level", 5)
        sleep_quality = survey_data.get("sleep_quality", 5)
        anxiety_level = survey_data.get("anxiety_level", 5)
        open_text = survey_data.get("open_text", "")
        risk_score = risk_data.get("composite_score", 30.0) if risk_data else 30.0
        risk_level = risk_data.get("risk_level", "low") if risk_data else "low"

        prompt = f"""
STUDENT PROFILE & WEEKLY SURVEY DATA:
------------------------------------
Student Name: {student_name}
Target Study Hours / Week: {study_hours} hours
Self-Reported Stress Level (1-10): {stress_level}
Self-Reported Sleep Quality (1-10): {sleep_quality}
Self-Reported Anxiety Level (1-10): {anxiety_level}
Calculated Composite Risk Score: {risk_score}% (Risk Level: {risk_level})
Student Open Notes / Reflections: "{open_text}"

INSTRUCTIONS FOR CURRICULUM ARCHITECT:
1. Construct a customized 7-day study plan (Saturday to Friday).
2. Adjust daily recommended hours based on total weekly hours ({study_hours} hrs/week).
3. If stress/anxiety is HIGH (level >= 7), reduce daily load and insert rest/recovery breaks.
4. Fill the exact JSON response template provided in system instructions.
"""
        config = types.GenerateContentConfig(
            system_instruction=MASTER_PROMPT_ADAPTIVE_STUDY_PLANNER,
            temperature=0.4,
            response_mime_type="application/json"
        )

        pool_size = len(self.api_keys_pool)
        for attempt in range(pool_size):
            curr_idx = (self.active_key_index + attempt) % pool_size
            target_key = self.api_keys_pool[curr_idx]
            try:
                client = genai.Client(api_key=target_key)
                loop = asyncio.get_running_loop()
                response = await loop.run_in_executor(
                    None, lambda: client.models.generate_content(model=self.model_name, contents=prompt, config=config)
                )
                raw_text = response.text
                if "{" in raw_text and "}" in raw_text:
                    json_str = raw_text[raw_text.find("{"):raw_text.rfind("}")+1]
                    res = json.loads(json_str)
                    self.active_key_index = curr_idx
                    return self.format_study_plan_response(res, study_hours, stress_level)
            except Exception as err:
                print(f"[AI PLANNER WARN] Key #{curr_idx+1} failed: {err}")
                continue

        return self.format_study_plan_response({}, study_hours, stress_level)

    def format_study_plan_response(self, raw_res: Dict[str, Any], study_hours: float, stress_level: int) -> Dict[str, Any]:
        overall_strategy = raw_res.get("overall_strategy") or raw_res.get("summary_ar") or f"خطة دراسية تكيّفية دقيقة مقسمة بالدقائق والجلسات المصغرة بناءً على استبيان الطالب ومستوى الضغط النفسي ({stress_level}/10)."
        workload_reduction = raw_res.get("workload_reduction") or f"تم توزيع الساعات المتاحة ({study_hours} ساعة/أسبوعياً) إلى جلسات دقيقة مدتها 30-45 دقيقة مع فترات تعافي ذهنياً."
        
        days = ["الأحد", "الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت"]
        schedule = []
        raw_schedule = raw_res.get("schedule", [])
        
        if raw_schedule and isinstance(raw_schedule, list) and len(raw_schedule) > 0:
            for d in raw_schedule:
                day_name = d.get("day", "اليوم")
                items = d.get("items", [])
                formatted_items = []
                for idx, it in enumerate(items):
                    formatted_items.append({
                        "id": it.get("id") or f"ai-{day_name}-{idx}",
                        "time": it.get("time") or "45 دقيقة",
                        "title": it.get("title") or "جلسة مراجعة دقيقة",
                        "type": it.get("type") or "study",
                        "status": "pending"
                    })
                schedule.append({"day": day_name, "items": formatted_items})
            return {
                "overall_strategy": overall_strategy,
                "summary_ar": overall_strategy,
                "summary_en": overall_strategy,
                "workload_reduction": workload_reduction,
                "schedule": schedule
            }
            
        # Smart Minute-Level Micro-Sessions Fallback
        for idx, day_name in enumerate(days):
            items = [
                {
                    "id": f"item-{idx}-1",
                    "time": "08:00 ص - 08:45 ص (45 دقيقة)",
                    "title": "مراجعة مفاهيم المقررات الأساسية وتلخيص القوانين الهامة",
                    "type": "study",
                    "status": "pending"
                },
                {
                    "id": f"item-{idx}-2",
                    "time": "08:45 ص - 09:15 ص (30 دقيقة)",
                    "title": "حل 5 تمارين تطبيقية ومسائل اختبارية محاكية",
                    "type": "practice",
                    "status": "pending"
                },
                {
                    "id": f"item-{idx}-3",
                    "time": "09:15 ص - 09:30 ص (15 دقيقة)",
                    "title": "🧘 استراحة ذهنية وتمرين التنفس العميق للتخلص من الضغط الأكاديمي",
                    "type": "wellness",
                    "status": "pending"
                },
                {
                    "id": f"item-{idx}-4",
                    "time": "09:30 ص - 10:15 ص (45 دقيقة)",
                    "title": "مراجعة وتثبيت المفاهيم المعقدة والتفاصيل الدقيقة والتأكد من الفهم",
                    "type": "study",
                    "status": "pending"
                }
            ]
            schedule.append({"day": day_name, "items": items})
            
        return {
            "overall_strategy": overall_strategy,
            "summary_ar": overall_strategy,
            "summary_en": overall_strategy,
            "workload_reduction": workload_reduction,
            "schedule": schedule
        }

    async def generate_adaptive_quiz(self, topic: str, count: int = 3, difficulty: str = "medium") -> Dict[str, Any]:
        """
        Executes Quiz Generation strictly using MASTER_PROMPT_PSYCHOMETRIC_QUIZ_GEN.
        Role: Master Psychometrician & Exam Item Creator.
        """
        if not HAS_GENAI or not self.api_keys_pool:
            return {"error": "No API key configured."}

        prompt = f"Generate {count} multiple choice questions on topic '{topic}' at difficulty level '{difficulty}'."
        config = types.GenerateContentConfig(
            system_instruction=MASTER_PROMPT_PSYCHOMETRIC_QUIZ_GEN,
            temperature=0.4,
            response_mime_type="application/json"
        )

        try:
            client = genai.Client(api_key=self.api_key)
            loop = asyncio.get_running_loop()
            response = await loop.run_in_executor(
                None, lambda: client.models.generate_content(model=self.model_name, contents=prompt, config=config)
            )
            return json.loads(response.text)
        except Exception as err:
            return {"error": str(err)}

ai_engine = GeminiAIEngine()
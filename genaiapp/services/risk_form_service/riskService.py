import pandas as pd
import numpy as np
import json
from openai import OpenAI
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity
from typing import Dict, List
from dotenv import load_dotenv
import os

# Load environment variables
load_dotenv()

# ==========================================================
# CONSTANTS & CONFIGURATION
# ==========================================================

SEVERITY_MAP = {
    "FATALITY": 100,
    "PERMANENT TOTAL OR PERMANENT PARTIAL DISABILITY": 100,
    "DAYS AWAY FROM WORK ONLY": 40,
    "DAYS AWAY FROM WORK & RESTRICTED ACTIVITY": 40,
    "DAYS RESTRICTED ACTIVITY ONLY": 15,
    "OCCUPATIONAL ILLNESS NOT DEGREE 1-6": 15,
    "NO DAYS AWAY FROM WORK, NO RESTRICTED ACTIVITY": 5,
    "NO DYS AWY FRM WRK,NO RSTR ACT": 5,
    "ACCIDENT ONLY": 5,
    "ALL OTHER CASES (INCLUDING FIRST AID)": 5,
    "INJURIES DUE TO NATURAL CAUSES": 5,
    "INJURIES INVOLVING NONEMPLOYEES": 5,
}

EXPOSURE_LABELS = {
    "10": "10-Continuous (more than 6 hours/day, every shift)",
    "6": "6-Frequent (2-6 hours/day, or 10+ exposures/shift)",
    "3": "3-Occasional (once per shift, or several times/week)",
    "2": "2-Infrequent (once per week, or a few times/month)",
    "1": "1-Rare (once per month or less)"
}
SEVERITY_LABELS = {
    "100": "100 - Fatal (Death or permanent total disability)",
    "40": "40 - Serious (Permanent partial disability)",
    "15": "15 - Moderate (Lost time injury, medical treatment)",
    "5": "5 - Minor (First aid only, no lost time)"
}
CONTROLS_LABELS = {
    "4": "+4 No controls in place",
    "3": "+3 Administrative only (signs, procedures, training)",
    "1": "+1 Engineering controls (guards, barriers, interlocks)",
    "0": "0 Multiple layers (engineering + admin + PPE)",
    "-1": "-1 Hazard eliminated or substituted"
}

OCCURRED_LABELS = {
    "3": "+3 Yes, at this site",
    "2": "+2 Yes, at similar operations in the industry",
    "1": "+1 Near-misses recorded but no actual incidents",
    "0": "0 No known incidents or near-misses"
}

REACT_LABELS = {
    "3": "+3 No warning — harm is instant ",
    "2": "+2 Limited warning — minimal reaction time",
    "1": "+1 Some warning — alarms or visible indicators",
    "0": "0 Clear warning — sufficient time to avoid harm"
}

RISK_BANDS = [
    (400, "VERY HIGH RISK ⛔"),
    (200, "HIGH RISK 🔴"),
    (70,  "MEDIUM RISK 🟡"),
    (0,   "LOW RISK 🟢"),
]

# Use absolute paths relative to the script's location
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
GENAIAPP_ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
CSV_PATH = os.path.join(GENAIAPP_ROOT, "output.csv")
EMBEDDINGS_PATH = os.path.join(GENAIAPP_ROOT, "Fulldata_Narra_Class_embeddings.npy")
TOP_K = 5


# ==========================================================
# CATEGORY MAPPING
# ==========================================================
VALID_CATEGORIES = [
    "Personal Safety",
    "Equipment & Machinery",
    "Geotechnical",
    "Ventilation & Air Quality",
    "Fire & Explosion",
    "Electrical",
    "Chemical & Hazmat",
    "Environmental",
    "Transport & Haulage",
    "Confined Space",
    "Emergency Preparedness",
    "Security",
]
# Category add new code


# ==========================================================
# GLOBAL STATE (Load once at startup)
# ==========================================================

class DataService:
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(DataService, cls).__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        print("\n📂 Loading data and model...")
        self.df = pd.read_csv(CSV_PATH)
        
        for col in ["NARRATIVE", "SUBUNIT", "ACTIVITY", "CLASSIFICATION",
                    "ACCIDENT_TYPE", "DEGREE_INJURY", "INJURY_SOURCE",
                    "NATURE_INJURY", "INJ_BODY_PART", "MINE_ID", "DOCUMENT_NO"]:
            self.df[col] = self.df[col].fillna("").astype(str)
        
        self.model = SentenceTransformer("all-MiniLM-L6-v2")
        self.embeddings = np.load(EMBEDDINGS_PATH)
        self._initialized = True
        print("✅ Data and model loaded.\n")


# ==========================================================
# SEMANTIC SEARCH
# ==========================================================

def search_incidents(query: str, top_k: int = TOP_K) -> pd.DataFrame:
    """Search incidents by semantic similarity to query."""
    service = DataService()
    query_emb = service.model.encode([query])
    scores = cosine_similarity(query_emb, service.embeddings)[0]
    top_indices = scores.argsort()[::-1][:top_k]
    results = service.df.iloc[top_indices].copy()
    results["_score"] = scores[top_indices]
    return results


# ==========================================================
# SEVERITY MAPPING
# ==========================================================

def map_severity(degree_injury: str) -> int:
    """Map DEGREE_INJURY to severity score."""
    key = degree_injury.strip().upper()
    if key in SEVERITY_MAP:
        return SEVERITY_MAP[key]
    for k, v in SEVERITY_MAP.items():
        if k in key or key in k:
            return v
    return 5


# ==========================================================
# FORMAT LABELS WITH DESCRIPTIONS
# ==========================================================

def get_severity_label(severity: int) -> str:
    """
    Map severity number to its full label description.
    Example: get_severity_label(40) -> '40 - Serious (Permanent partial disability)'
    """
    severity_key = str(severity)
    return SEVERITY_LABELS.get(severity_key, f"Unknown severity: {severity}")


def format_field_with_label(field_name: str, value: str) -> str:
    """
    Format a field value with its full description as a single string.
    
    Returns string with numeric value and description combined.
    Example: format_field_with_label('exposure', '6') 
    -> '6 Frequent (2-6 hours/day, or 10+ exposures/shift)'
    """
    labels_map = {
        'exposure': EXPOSURE_LABELS,
        'controls': CONTROLS_LABELS,
        'occurred': OCCURRED_LABELS,
        'react': REACT_LABELS,
    }
    
    value_str = str(value).strip()
    label_dict = labels_map.get(field_name.lower(), {})
    display = label_dict.get(value_str, f"Unknown: {value_str}")
    
    return display


# ==========================================================
# LLM AUTOFILL
# ==========================================================

def autofill_with_llm(query: str, incidents_df: pd.DataFrame) -> dict:
    """Call GPT-4.1-mini to autofill risk assessment fields."""
    api_key = os.getenv("OPENAI_API_KEY")
    client = OpenAI(api_key=api_key)

    incident_summary = ""
    for i, (_, row) in enumerate(incidents_df.iterrows(), 1):
        incident_summary += (
            f"Incident {i}: "
            f"MINE_ID=\"{row['MINE_ID']}\", "
            f"DOCUMENT_NO=\"{row['DOCUMENT_NO']}\", "
            f"DEGREE_INJURY=\"{row['DEGREE_INJURY']}\", "
            f"CLASSIFICATION=\"{row['CLASSIFICATION']}\", "
            f"ACCIDENT_TYPE=\"{row['ACCIDENT_TYPE']}\", "
            f"SUBUNIT=\"{row['SUBUNIT']}\", "
            f"ACTIVITY=\"{row['ACTIVITY']}\", "
            f"INJURY_SOURCE=\"{row['INJURY_SOURCE']}\", "
            f"NARRATIVE=\"{row['NARRATIVE']}\"\n"
        )
    categories_list = "\n".join(f'   - "{c}"' for c in VALID_CATEGORIES)
    prompt = f"""You are a mining safety expert. Based on these {len(incidents_df)} historical accident records, fill a risk assessment form by returning ONLY a valid JSON object (no markdown, no extra text).
USER QUERY: "{query}"

Based on this user query AND the {len(incidents_df)} historical accident records below, fill a risk assessment form by returning ONLY a valid JSON object (no markdown, no extra text)
ACCIDENT RECORDS:
{incident_summary}

INSTRUCTIONS FOR EACH FIELD:

1. "risk_title": A concise, specific title (max 10 words) describing the primary risk identified, grounded in the USER QUERY first and the incidents second. Example: "Caught-in Hazard During Conveyor Belt Maintenance".

2. "category": Choose exactly ONE category that best fits the USER QUERY and incidents from this list:
{categories_list}

3. "risk_description": A 2-3 sentence narrative summary that primarily reflects the USER QUERY, supported by what happened in the incident NARRATIVE fields.
   - Describe WHAT actually occurred (common events, actions, failure points) relevant to the user's described hazard.
   - Mention the typical worker activity, how the harm came about, and the body parts or outcomes involved.
   - Do NOT use generic hazard language — ground this in the actual events described in the USER QUERY and narratives.
   - Example: "Workers were struck by moving conveyor belts or caught in pinch points during routine maintenance tasks while the equipment was still energised. In several incidents, workers reached into moving parts without lockout procedures in place, resulting in crush injuries to hands and fingers. One incident resulted in amputation."

4. "severity": Determine the single most appropriate severity score by considering BOTH the outcome described in the USER QUERY and the DEGREE_INJURY values across matched incidents — but the USER QUERY's described outcome takes priority when it implies a clearly different severity than the matched incidents (the matched incidents are similar hazards, not necessarily identical outcomes).
   - "100" = Fatality / Catastrophic — Death or multiple fatalities. The highest possible consequence and benchmark for all other levels.
   - "70"  = Permanent Disability — Permanent total or partial disability; life-altering but non-fatal (e.g. loss of limb, permanent impairment, blindness/loss of eyesight).
   - "40"  = Serious Injury / Lost-Time Injury — Significant injury requiring days away from work and recovery, but without permanent life-altering effects (e.g. hospitalisation, fractures, serious trauma).
   - "15"  = Restricted Work Injury — Injury requiring medical treatment or work restrictions; worker can still perform some duties (e.g. light duties, occupational illness, treatment beyond first aid).
   - "5"   = Minor Injury — First aid only or minimal treatment; no lost time, no restrictions (e.g. minor cuts, bruises, near-misses, accident only).
   If the USER QUERY explicitly or implicitly describes a permanent/life-altering outcome (e.g. blindness, loss of limb, amputation, paralysis), assign "70" or higher even if the matched incidents skew lower. If incidents are mixed, lean toward the more severe end.

5. "exposure": Based on the USER QUERY's described activity (and ACTIVITY/SUBUNIT fields as supporting context), how often would a worker typically be exposed to this hazard?
   - "10" = Continuous (more than 6 hours/day, every shift)
   - "6"  = Frequent (2-6 hours/day, or 10+ exposures/shift)
   - "3"  = Occasional (once per shift, or several times/week)
   - "2"  = Infrequent (once per week, or a few times/month)
   - "1"  = Rare (once per month or less)


6. "controls": Based on the ACTIVITY, CLASSIFICATION, and INJURY_SOURCE, what level of controls would typically be in place for this type of work?
   - "4"  = No controls in place
   - "3"  = Administrative only (signs, procedures, training)
   - "1"  = Engineering controls (guards, barriers, interlocks)
   - "0"  = Multiple layers (engineering + admin + PPE)
   - "-1" = Hazard eliminated or substituted

7. "occurred": Based on MINE_ID patterns across the matched incidents — are these incidents from the same mine or different mines?
   - "3" = Yes, at this site (incidents share the same MINE_ID)
   - "2" = Yes, in the industry (incidents from different MINE_IDs, same type of accident)
   - "1" = Near-misses recorded but no actual incidents
   - "0" = No known incidents or near-misses

8. "react": Based on the USER QUERY and ACCIDENT_TYPE/CLASSIFICATION, how much warning does a worker typically get before harm occurs?
   - "3" = No warning — harm is instant (e.g. caught in machinery, electric shock, explosion)
   - "2" = Limited warning — minimal reaction time (e.g. fast-moving objects, sudden spills)
   - "1" = Some warning — alarms or visible indicators present
   - "0" = Clear warning — sufficient time to avoid harm

Return ONLY this JSON (no other text):
{{"risk_title":"...","category":"...","risk_description":"...","severity":"...","exposure":"...","occurred":"...","react":"...","rationale":{{"severity":"1 sentence","exposure":"1 sentence","controls":"1 sentence","occurred":"1 sentence","react":"1 sentence"}}}}"""
    response = client.chat.completions.create(
        model="gpt-4.1-mini",
        max_tokens=1000,
        messages=[{"role": "user", "content": prompt}]
    )

    raw = response.choices[0].message.content.strip()
    raw = raw.replace("```json", "").replace("```", "").strip()
    return json.loads(raw)


# ==========================================================
# RISK CALCULATION
# ==========================================================

def calculate_risk_score(severity: int, llm_result: dict) -> tuple:
    """Calculate risk score and label from severity and LLM results."""
    exposure = float(llm_result["exposure"])
    controls = float(llm_result["controls"])
    occurred = float(llm_result["occurred"])
    react = float(llm_result["react"])

    probability = controls + occurred + react
    risk_score = severity * exposure * probability

    risk_label = "UNKNOWN"
    for threshold, label in RISK_BANDS:
        if risk_score >= threshold:
            risk_label = label
            break

    return risk_score, risk_label


# ==========================================================
# HEALTH CHECK
# ==========================================================

def check_service_health() -> Dict[str, str]:
    """Verify all resources are loaded."""
    try:
        service = DataService()
        return {
            "status": "healthy",
            "message": f"Service ready. Loaded {len(service.df)} incidents."
        }
    except Exception as e:
        return {
            "status": "unhealthy",
            "message": f"Error: {str(e)}"
        }

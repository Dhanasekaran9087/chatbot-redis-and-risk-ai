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
CSV_PATH = os.path.join(SCRIPT_DIR, "output.csv")
EMBEDDINGS_PATH = os.path.join(SCRIPT_DIR, "Fulldata_Narra_Class_embeddings.npy")
TOP_K = 5
# Category add new code

# ==========================================================
# CATEGORY MAPPING
# ==========================================================

CATEGORY_MAPPING = {
    'MACHINERY': 'Equipment & Machinery',
    'OTHER': 'Other',
    'STEPPING OR KNEELING ON OBJECT': 'Personal Safety',
    'HANDLING OF MATERIALS': 'Personal Safety',
    'DISORDERS (REPEATED TRAUMA)': 'Personal Safety',
    'HANDTOOLS (NONPOWERED)': 'Equipment & Machinery',
    'SLIP OR FALL OF PERSON': 'Personal Safety',
    'HOISTING': 'Equipment & Machinery',
    'POWERED HAULAGE': 'Transport & Haulage',
    'FIRE': 'Fire & Explosion',
    'FALL OF ROOF OR BACK': 'Geotechnical',
    'EXPLODING VESSELS UNDER PRESSURE': 'Fire & Explosion',
    'DISORDERS (PHYSICAL AGENTS)': 'Personal Safety',
    'ENTRAPMENT': 'Confined Space',
    'FALLING/SLIDING/ROLLING MATERIALS': 'Geotechnical',
    'DUST DISEASE OF LUNGS': 'Ventilation & Air Quality',
    'STRIKING OR BUMPING': 'Personal Safety',
    'ELECTRICAL': 'Electrical',
    'IGNITION OR EXPLOSION OF GAS OR DUST': 'Fire & Explosion',
    'FALL OF FACE/RIB/PILLAR/SIDE/HIGHWALL': 'Geotechnical',
    'INUNDATION': 'Geotechnical',
    'OCCUPATIONAL SKIN DISEASES': 'Chemical & Hazmat',
    'EXPLOSIVES AND BREAKING AGENTS': 'Fire & Explosion',
    'NONPOWERED HAULAGE': 'Transport & Haulage',
    'RESPIRATORY CONDITIONS (TOXIC AGENTS)': 'Chemical & Hazmat',
    'ALL OTHER OCCUPATIONAL ILLNESSES': 'Personal Safety',
    'IMPOUNDMENT': 'Environmental',
    'POISONING (TOXIC MATERIALS)': 'Chemical & Hazmat'
}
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
# Category add new code


# ==========================================================
# GET CATEGORY FROM INCIDENTS
# ==========================================================

def get_category_from_incidents(incidents_df: pd.DataFrame) -> str:
    """
    Determine the primary risk category from incidents.
    Uses highest-weighted category based on incident similarity scores.
    """
    category_scores = {}
    
    for _, row in incidents_df.iterrows():
        cls = str(row["CLASSIFICATION"]).strip()
        category = CATEGORY_MAPPING.get(cls, "Other")
        score = row.get("_score", 1.0)
        category_scores[category] = category_scores.get(category, 0) + score
    
    if category_scores:
        best_category = max(category_scores, key=category_scores.get)
        return best_category
    return "Other"

# Category add new code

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

def autofill_with_llm(incidents_df: pd.DataFrame) -> dict:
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

    prompt = f"""You are a mining safety expert. Based on these {len(incidents_df)} historical accident records, fill a risk assessment form by returning ONLY a valid JSON object (no markdown, no extra text).

ACCIDENT RECORDS:
{incident_summary}

INSTRUCTIONS FOR EACH FIELD:

1. "exposure": Based on the ACTIVITY type and SUBUNIT, how often would a worker typically be exposed to this hazard?
   - "10" = Continuous (more than 6 hours/day, every shift)
   - "6"  = Frequent (2-6 hours/day, or 10+ exposures/shift)
   - "3"  = Occasional (once per shift, or several times/week)
   - "2"  = Infrequent (once per week, or a few times/month)
   - "1"  = Rare (once per month or less)

2. "controls": Based on the ACTIVITY, CLASSIFICATION, and INJURY_SOURCE, what level of controls would typically be in place for this type of work?
   - "4"  = No controls in place
   - "3"  = Administrative only (signs, procedures, training)
   - "1"  = Engineering controls (guards, barriers, interlocks)
   - "0"  = Multiple layers (engineering + admin + PPE)
   - "-1" = Hazard eliminated or substituted

3. "occurred": Based on MINE_ID patterns across the matched incidents — are these incidents from the same mine or different mines?
   - "3" = Yes, at this site (incidents share the same MINE_ID)
   - "2" = Yes, in the industry (incidents from different MINE_IDs, same type of accident)
   - "1" = Near-misses recorded but no actual incidents
   - "0" = No known incidents or near-misses

4. "react": Based on ACCIDENT_TYPE and CLASSIFICATION, how much warning does a worker typically get before harm occurs?
   - "3" = No warning — harm is instant (e.g. caught in machinery, electric shock, explosion)
   - "2" = Limited warning — minimal reaction time (e.g. fast-moving objects, sudden spills)
   - "1" = Some warning — alarms or visible indicators present
   - "0" = Clear warning — sufficient time to avoid harm

Return ONLY this JSON (no other text):
{{"exposure":"...","controls":"...","occurred":"...","react":"...","rationale":{{"exposure":"1 sentence","controls":"1 sentence","occurred":"1 sentence","react":"1 sentence"}}}}"""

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

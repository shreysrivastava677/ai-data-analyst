from typing import List, Dict, Any
from app.llm.adapter import generate_structured_response
from app.llm.prompts import SYSTEM_PROMPT
from app.contracts.analysis import AnalysisPlan
import json

def generate_plan(question: str, datasets_schema: List[Dict[str, Any]], history: List[Dict[str, str]] = None) -> AnalysisPlan:
    schema_str = json.dumps(datasets_schema, indent=2)
    system_msg = SYSTEM_PROMPT.format(schema_info=schema_str)
    
    messages = [{"role": "system", "content": system_msg}]
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": question})
    
    plan = generate_structured_response(messages, AnalysisPlan)
    return plan

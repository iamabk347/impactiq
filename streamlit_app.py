import json
import re
import csv
from io import BytesIO, StringIO
from datetime import date

import streamlit as st
from snowflake.snowpark.context import get_active_session

st.set_page_config(
    page_title="ImpactIQ",
    page_icon="🚀",
    layout="wide"
)

session = get_active_session()
MODEL_NAME = "mistral-large"

# --------------------------------------------------
# STYLING
# --------------------------------------------------

st.markdown("""
<style>
.main-title {
    font-size: 44px;
    font-weight: 800;
    margin-bottom: 0px;
}
.sub-title {
    font-size: 18px;
    color: #777;
    margin-bottom: 25px;
}
.section-card {
    padding: 18px;
    border-radius: 14px;
    border: 1px solid rgba(120,120,120,0.25);
    background-color: rgba(120,120,120,0.08);
    margin-bottom: 16px;
}
.lineage-box {
    padding: 14px 16px;
    border-radius: 14px;
    border: 1px solid rgba(120,120,120,0.35);
    background-color: rgba(120,120,120,0.10);
    min-width: 190px;
    max-width: 260px;
    text-align: center;
    margin: 6px;
}
.lineage-arrow {
    font-size: 28px;
    margin: 0px 4px;
    color: #7aa2ff;
}
.lineage-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    margin-top: 14px;
    margin-bottom: 20px;
}
.small-muted {
    color: #888;
    font-size: 13px;
}
</style>
""", unsafe_allow_html=True)

st.markdown('<div class="main-title">🚀 ImpactIQ v1.0</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="sub-title">AI-powered change impact, governance, lineage, risk intelligence, cost, security and release readiness assistant for data teams.</div>',
    unsafe_allow_html=True
)

st.write(
    "ImpactIQ helps data teams convert requirement changes into updated documentation, "
    "intelligent impact lineage, change risk intelligence, governance checks, cost/resource insights, "
    "test cases, Jira stories, release notes and implementation recommendations."
)

# --------------------------------------------------
# HELPER FUNCTIONS
# --------------------------------------------------

def extract_json(text: str):
    text = str(text).strip()

    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass

    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        parsed = json.loads(match.group(0))
        if isinstance(parsed, dict):
            return parsed

    raise ValueError("Could not parse valid JSON object from Cortex response.")


def call_cortex(prompt: str):
    safe_prompt = prompt.replace("$$", "\\$\\$")

    sql = f"""
    SELECT SNOWFLAKE.CORTEX.COMPLETE(
        '{MODEL_NAME}',
        $${safe_prompt}$$
    ) AS RESPONSE
    """

    result = session.sql(sql).collect()[0]["RESPONSE"]
    return extract_json(str(result))


def safe_list(data):
    return data if isinstance(data, list) else []


def safe_dict(data):
    return data if isinstance(data, dict) else {}


def read_txt_file(uploaded_file):
    return uploaded_file.getvalue().decode("utf-8", errors="ignore")


def read_csv_file(uploaded_file):
    text = uploaded_file.getvalue().decode("utf-8", errors="ignore")
    output = StringIO()
    reader = csv.reader(StringIO(text))

    for row in reader:
        output.write(" | ".join(row) + "\n")

    return output.getvalue()


def read_pdf_file(uploaded_file):
    try:
        import PyPDF2

        reader = PyPDF2.PdfReader(BytesIO(uploaded_file.getvalue()))
        text = ""

        for page in reader.pages:
            text += page.extract_text() or ""

        return text
    except Exception as e:
        return f"[Could not extract PDF text from {uploaded_file.name}. Error: {e}]"


def read_docx_file(uploaded_file):
    try:
        import docx

        document = docx.Document(BytesIO(uploaded_file.getvalue()))
        return "\n".join([paragraph.text for paragraph in document.paragraphs])
    except Exception as e:
        return f"[Could not extract DOCX text from {uploaded_file.name}. Error: {e}]"


def read_xlsx_file(uploaded_file):
    try:
        import openpyxl

        workbook = openpyxl.load_workbook(BytesIO(uploaded_file.getvalue()), data_only=True)
        text = ""

        for sheet_name in workbook.sheetnames:
            sheet = workbook[sheet_name]
            text += f"\nSheet: {sheet_name}\n"

            for row in sheet.iter_rows(values_only=True):
                row_values = [str(cell) if cell is not None else "" for cell in row]
                text += " | ".join(row_values) + "\n"

        return text
    except Exception as e:
        return f"[Could not extract XLSX text from {uploaded_file.name}. Error: {e}]"


def read_uploaded_file(uploaded_file):
    file_name = uploaded_file.name.lower()

    if file_name.endswith(".txt"):
        return read_txt_file(uploaded_file)

    if file_name.endswith(".csv"):
        return read_csv_file(uploaded_file)

    if file_name.endswith(".pdf"):
        return read_pdf_file(uploaded_file)

    if file_name.endswith(".docx"):
        return read_docx_file(uploaded_file)

    if file_name.endswith(".xlsx"):
        return read_xlsx_file(uploaded_file)

    return f"[Unsupported file type: {uploaded_file.name}]"


def combine_uploaded_files(uploaded_files, section_name):
    combined = f"\n\n===== {section_name} =====\n"

    if not uploaded_files:
        combined += "No files uploaded.\n"
        return combined

    for uploaded_file in uploaded_files:
        file_text = read_uploaded_file(uploaded_file)
        combined += f"\n--- File: {uploaded_file.name} ---\n"
        combined += file_text[:12000]
        combined += "\n"

    return combined


def get_risk_color_label(risk_level):
    risk = str(risk_level or "").lower()
    if "high" in risk or "critical" in risk:
        return "High"
    if "medium" in risk or "moderate" in risk:
        return "Medium"
    if "low" in risk:
        return "Low"
    return "Not specified"


def get_score_status(score):
    try:
        score = int(score)
    except Exception:
        return "Not available"

    if score >= 80:
        return "Strong"
    if score >= 60:
        return "Moderate"
    return "Needs attention"


def build_lineage_from_impact(impact):
    fallback = []

    for item in safe_list(impact.get("impacted_pipelines", [])):
        fallback.append({
            "layer": "Pipeline",
            "component": item,
            "impact": "Pipeline may require mapping, transformation, scheduling, or validation updates.",
            "risk": "Medium",
            "recommended_action": "Review pipeline mapping, dependencies, test coverage and runtime impact."
        })

    for item in safe_list(impact.get("impacted_tables", [])):
        fallback.append({
            "layer": "Data Object",
            "component": item,
            "impact": "Table or view may require schema, data quality or downstream dependency review.",
            "risk": "Medium",
            "recommended_action": "Validate schema changes, null handling, historical data and downstream joins."
        })

    for item in safe_list(impact.get("impacted_semantic_models", [])):
        fallback.append({
            "layer": "Semantic Model",
            "component": item,
            "impact": "Semantic layer may require measure, relationship, or filter logic updates.",
            "risk": "Medium",
            "recommended_action": "Review relationships, measures, filters, row-level security and refresh impact."
        })

    for item in safe_list(impact.get("impacted_reports_dashboards", [])):
        fallback.append({
            "layer": "Report / Dashboard",
            "component": item,
            "impact": "Dashboard visuals, filters, KPI calculations or user validation may be affected.",
            "risk": "Medium",
            "recommended_action": "Perform visual regression testing and business UAT."
        })

    for item in safe_list(impact.get("impacted_kpis", [])):
        fallback.append({
            "layer": "Business KPI",
            "component": item,
            "impact": "Business metric may change due to new logic, fields, dimensions or filters.",
            "risk": "Medium",
            "recommended_action": "Validate KPI definition with business owner and compare against prior baseline."
        })

    return fallback


def build_default_risk_heatmap(result):
    impact = safe_dict(result.get("impact_analysis", {}))
    gov = safe_dict(result.get("governance_security", {}))
    cost = safe_dict(result.get("cost_resource_impact", {}))

    return [
        {
            "component": "Source systems",
            "risk_level": "Medium" if impact.get("impacted_tables") else "Low",
            "reason": "Source availability, field definition and source data quality need validation.",
            "mitigation": "Confirm source ownership, field availability and source-to-target mapping."
        },
        {
            "component": "Pipelines",
            "risk_level": "Medium" if impact.get("impacted_pipelines") else "Low",
            "reason": "Pipeline mappings, schedules and runtime may change.",
            "mitigation": "Run regression tests and monitor pipeline runtime after deployment."
        },
        {
            "component": "Data warehouse objects",
            "risk_level": "Medium" if impact.get("impacted_tables") else "Low",
            "reason": "Schema, joins, views and transformations may be affected.",
            "mitigation": "Validate schema changes, query performance and downstream dependencies."
        },
        {
            "component": "Semantic models",
            "risk_level": "Medium" if impact.get("impacted_semantic_models") else "Low",
            "reason": "Relationships, measures and filters may require updates.",
            "mitigation": "Validate model refresh, relationships and calculation accuracy."
        },
        {
            "component": "Reports and KPIs",
            "risk_level": "High" if impact.get("impacted_reports_dashboards") and impact.get("impacted_kpis") else "Medium",
            "reason": "Business-facing outputs may change and need sign-off.",
            "mitigation": "Perform UAT with dashboard owners and compare KPI outputs before and after change."
        },
        {
            "component": "Governance and security",
            "risk_level": gov.get("security_impact_level", "Low"),
            "reason": "Sensitive data, PII, access control or approval requirements may be impacted.",
            "mitigation": "Confirm data classification, RBAC, masking and audit requirements."
        },
        {
            "component": "Cost and capacity",
            "risk_level": cost.get("cost_impact_level", "Low"),
            "reason": "Additional processing, refreshes or storage may affect platform usage.",
            "mitigation": "Monitor warehouse credits, pipeline runtime, refresh duration and storage growth."
        }
    ]


def build_markdown_report(result, project_name, change_title, current_version, target_version):
    doc = f"""
# ImpactIQ Change Governance Report

## Project
{project_name}

## Change Title
{change_title}

## Version
Current Version: {current_version}  
Target Version: {target_version}

## Executive Summary
{result.get("executive_summary", "")}

## AI Recommendation
{result.get("ai_recommendation", "")}

## Overall Scores
- Governance Score: {result.get("governance_score", "N/A")}/100
- Risk Score: {result.get("risk_score", "N/A")}/100
- Release Readiness Score: {result.get("release_readiness_score", "N/A")}/100
- Business Value Score: {result.get("business_value_score", "N/A")}/100

## Intelligent Impact Lineage
"""

    lineage = safe_list(result.get("intelligent_impact_lineage", []))
    for item in lineage:
        doc += f"""
### {item.get('layer', '')}: {item.get('component', '')}
- Impact: {item.get('impact', '')}
- Risk: {item.get('risk', '')}
- Recommended Action: {item.get('recommended_action', '')}
"""

    risk = safe_dict(result.get("change_risk_intelligence", {}))
    doc += f"""
## Change Risk Intelligence
- Deployment Risk Score: {risk.get('deployment_risk_score', 'N/A')}/100
- Delay Probability: {risk.get('delay_probability', 'N/A')}%
- Overall Risk Level: {risk.get('overall_risk_level', 'N/A')}
- Risk Summary: {risk.get('risk_summary', '')}

### Key Risk Drivers
"""
    for item in safe_list(risk.get("key_risk_drivers", [])):
        doc += f"- {item}\n"

    doc += "\n### Risk Mitigation Plan\n"
    for item in safe_list(risk.get("risk_mitigation_plan", [])):
        doc += f"- {item}\n"

    version_compare = safe_dict(result.get("version_comparison", {}))
    doc += f"""
## Version Comparison
### Added
"""
    for item in safe_list(version_compare.get("added", [])):
        doc += f"- {item}\n"
    doc += "\n### Modified\n"
    for item in safe_list(version_compare.get("modified", [])):
        doc += f"- {item}\n"
    doc += "\n### Removed\n"
    for item in safe_list(version_compare.get("removed", [])):
        doc += f"- {item}\n"
    doc += f"\n### Version Comparison Summary\n{version_compare.get('summary', '')}\n"

    doc += "\n## Requirement Document Update\n"
    requirement_doc = safe_dict(result.get("requirement_document_update", {}))
    for key, value in requirement_doc.items():
        doc += f"\n### {key.replace('_', ' ').title()}\n{value}\n"

    doc += "\n## Version Control\n"
    version_control = safe_dict(result.get("version_control", {}))
    for key, value in version_control.items():
        doc += f"- **{key.replace('_', ' ').title()}**: {value}\n"

    doc += "\n## Impact Analysis\n"
    impact = safe_dict(result.get("impact_analysis", {}))
    for key, value in impact.items():
        doc += f"\n### {key.replace('_', ' ').title()}\n"
        if isinstance(value, list):
            for item in value:
                doc += f"- {item}\n"
        else:
            doc += f"{value}\n"

    doc += "\n## Governance and Security\n"
    governance = safe_dict(result.get("governance_security", {}))
    for key, value in governance.items():
        doc += f"\n### {key.replace('_', ' ').title()}\n"
        if isinstance(value, list):
            for item in value:
                doc += f"- {item}\n"
        else:
            doc += f"{value}\n"

    doc += "\n## Cost and Resource Impact\n"
    cost = safe_dict(result.get("cost_resource_impact", {}))
    for key, value in cost.items():
        doc += f"\n### {key.replace('_', ' ').title()}\n"
        if isinstance(value, list):
            for item in value:
                doc += f"- {item}\n"
        else:
            doc += f"{value}\n"

    doc += "\n## Test Cases\n"
    for test in safe_list(result.get("test_cases", [])):
        doc += f"""
### {test.get("test_name", "")}
- Type: {test.get("test_type", "")}
- Description: {test.get("description", "")}
- Expected Result: {test.get("expected_result", "")}
"""

    doc += "\n## Jira Stories\n"
    for story in safe_list(result.get("jira_stories", [])):
        doc += f"""
### {story.get("title", "")}
- Story Type: {story.get("story_type", "")}
- User Story: {story.get("user_story", "")}
- Acceptance Criteria:
"""
        for ac in safe_list(story.get("acceptance_criteria", [])):
            doc += f"  - {ac}\n"

    doc += "\n## Release Notes\n"
    release_notes = safe_dict(result.get("release_notes", {}))
    for key, value in release_notes.items():
        doc += f"\n### {key.replace('_', ' ').title()}\n"
        if isinstance(value, list):
            for item in value:
                doc += f"- {item}\n"
        else:
            doc += f"{value}\n"

    doc += "\n## Action Plan\n"
    for action in safe_list(result.get("action_plan", [])):
        doc += f"- {action}\n"

    return doc


# --------------------------------------------------
# PROMPT
# --------------------------------------------------

def build_change_governance_prompt(
    project_name,
    current_version,
    target_version,
    business_area,
    platform_stack,
    change_title,
    change_request,
    existing_requirement_doc,
    existing_data_assets,
    current_resource_usage,
    governance_policy,
    uploaded_document_context,
    current_version_doc,
    new_version_doc,
    jira_key,
    confluence_url,
    deadline,
    priority
):
    return f"""
You are a senior data solution architect, data governance lead, business analyst, data engineering lead, release manager and QA lead.

Analyze the following data project requirement change.

Project Name:
{project_name}

Current Version:
{current_version}

Target Version:
{target_version}

Business Area:
{business_area}

Priority:
{priority}

Deadline:
{deadline}

Technology / Platform Stack:
{platform_stack}

Change Title:
{change_title}

Requirement Change Request:
{change_request}

Existing Requirement Document:
{existing_requirement_doc}

Existing Data Assets / Pipelines / Reports:
{existing_data_assets}

Current Resource Usage / Cost Context:
{current_resource_usage}

Governance / Security Policy Context:
{governance_policy}

Uploaded Project Document Context:
{uploaded_document_context}

Current Version Document / Notes:
{current_version_doc}

New Version Document / Notes:
{new_version_doc}

Jira Issue Key Context:
{jira_key}

Confluence Page Context:
{confluence_url}

Return ONLY valid JSON in this exact structure:

{{
  "executive_summary": "short executive summary",
  "ai_recommendation": "Proceed / Proceed with conditions / Needs review / Do not proceed, with explanation",
  "governance_score": 0,
  "risk_score": 0,
  "release_readiness_score": 0,
  "business_value_score": 0,
  "intelligent_impact_lineage": [
    {{
      "layer": "Source / Pipeline / Warehouse / Semantic Model / Dashboard / KPI / Governance / Cost",
      "component": "component name",
      "impact": "specific impact",
      "risk": "Low / Medium / High",
      "recommended_action": "specific action"
    }}
  ],
  "change_risk_intelligence": {{
    "deployment_risk_score": 0,
    "delay_probability": 0,
    "overall_risk_level": "Low / Medium / High / Critical",
    "risk_summary": "short risk summary",
    "key_risk_drivers": ["driver 1", "driver 2"],
    "risk_mitigation_plan": ["mitigation 1", "mitigation 2"],
    "approval_blockers": ["blocker 1", "blocker 2"]
  }},
  "version_comparison": {{
    "added": ["added item 1", "added item 2"],
    "modified": ["modified item 1", "modified item 2"],
    "removed": ["removed item 1", "removed item 2"],
    "summary": "short summary of what changed between versions"
  }},
  "requirement_document_update": {{
    "updated_business_requirement": "updated BRD style requirement",
    "updated_functional_requirement": "updated FRD style requirement",
    "updated_data_requirement": "updated data requirement",
    "updated_acceptance_criteria": "updated acceptance criteria",
    "assumptions": "key assumptions",
    "open_questions": "open questions for business or technical team"
  }},
  "version_control": {{
    "current_version": "current version",
    "new_version": "new version",
    "change_type": "Minor / Major / Patch",
    "change_summary": "summary of version change",
    "approval_required_from": "roles or owners required for approval"
  }},
  "impact_analysis": {{
    "impacted_tables": ["table 1", "table 2"],
    "impacted_pipelines": ["pipeline 1", "pipeline 2"],
    "impacted_reports_dashboards": ["dashboard 1", "dashboard 2"],
    "impacted_kpis": ["kpi 1", "kpi 2"],
    "impacted_semantic_models": ["model 1", "model 2"],
    "lineage_impact_summary": "source to report lineage impact summary",
    "engineering_impact": "data engineering implementation impact",
    "analytics_impact": "BI/reporting impact",
    "estimated_effort": "estimated development, testing and deployment effort"
  }},
  "governance_security": {{
    "security_impact_level": "Low / Medium / High",
    "sensitive_data_detected": ["field 1", "field 2"],
    "pii_detected": ["field 1", "field 2"],
    "data_classification": ["classification 1", "classification 2"],
    "access_control_impact": "RBAC or access change impact",
    "data_ownership_updates": "business owner, technical owner, steward updates",
    "compliance_considerations": ["GDPR", "UK GDPR", "SOC2", "HIPAA", "Internal policy"],
    "audit_trail_required": "audit trail notes",
    "security_recommendations": ["recommendation 1", "recommendation 2"]
  }},
  "cost_resource_impact": {{
    "cost_impact_level": "Low / Medium / High",
    "snowflake_impact": "credit, warehouse, query or storage impact",
    "azure_adf_impact": "pipeline run or integration runtime cost impact",
    "fabric_powerbi_impact": "capacity, refresh or dataset impact",
    "storage_impact": "storage growth impact",
    "resource_monitoring_notes": "what should be monitored",
    "capacity_forecast": "forecast based on current and expected usage",
    "cost_optimization_recommendations": ["recommendation 1", "recommendation 2"]
  }},
  "test_cases": [
    {{
      "test_name": "test case name",
      "test_type": "Functional / Data Validation / Regression / UAT / Security",
      "description": "test description",
      "expected_result": "expected result"
    }}
  ],
  "jira_stories": [
    {{
      "story_type": "Epic / User Story / Task / Bug",
      "title": "story title",
      "user_story": "As a... I want... so that...",
      "acceptance_criteria": ["criteria 1", "criteria 2"]
    }}
  ],
  "release_notes": {{
    "release_summary": "release summary",
    "added": ["item 1", "item 2"],
    "modified": ["item 1", "item 2"],
    "impacted_components": ["component 1", "component 2"],
    "known_risks": ["risk 1", "risk 2"],
    "rollback_notes": "rollback notes"
  }},
  "action_plan": ["step 1", "step 2", "step 3"]
}}

Rules:
- Scores must be between 0 and 100.
- Deployment risk score means probability/level of implementation complexity, delay, governance friction or release risk.
- Delay probability must be 0 to 100.
- Intelligent impact lineage must show the flow from source or requirement through pipelines, warehouse objects, semantic layer, reports and KPIs where possible.
- Version comparison must compare current version notes/documentation against new version notes/change request/uploaded context.
- Use uploaded documents as supporting context.
- If uploaded files and manual context conflict, mention this under assumptions or open questions.
- Jira and Confluence fields are placeholders unless actual exported content is uploaded. Do not claim live integration.
- Focus on data engineering, analytics, dashboards, pipelines, data governance, security, cost and release readiness.
- If exact resource numbers are not available, provide reasoned estimates and clearly say what needs validation.
- Do not return markdown.
- Do not return anything outside JSON.
"""


# --------------------------------------------------
# DISPLAY FUNCTIONS
# --------------------------------------------------

def show_executive_summary(r):
    st.markdown("## 4️⃣ ImpactIQ Executive Summary")

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.metric("Governance Score", f"{r.get('governance_score', 'N/A')}/100", get_score_status(r.get('governance_score')))
    with c2:
        st.metric("Risk Score", f"{r.get('risk_score', 'N/A')}/100", get_score_status(r.get('risk_score')))
    with c3:
        st.metric("Release Readiness", f"{r.get('release_readiness_score', 'N/A')}/100", get_score_status(r.get('release_readiness_score')))
    with c4:
        st.metric("Business Value", f"{r.get('business_value_score', 'N/A')}/100", get_score_status(r.get('business_value_score')))

    risk = safe_dict(r.get("change_risk_intelligence", {}))
    if risk:
        c5, c6, c7 = st.columns(3)
        with c5:
            st.metric("Deployment Risk", f"{risk.get('deployment_risk_score', 'N/A')}/100")
        with c6:
            st.metric("Delay Probability", f"{risk.get('delay_probability', 'N/A')}%")
        with c7:
            st.metric("Overall Risk", risk.get("overall_risk_level", "N/A"))

    st.markdown("### Executive Summary")
    st.info(r.get("executive_summary", ""))

    st.markdown("### AI Recommendation")
    st.success(r.get("ai_recommendation", ""))


def show_requirement_update(r, current_version, target_version):
    st.markdown("## 📄 Requirement Update")

    req = safe_dict(r.get("requirement_document_update", {}))
    version = safe_dict(r.get("version_control", {}))

    v1, v2, v3 = st.columns(3)
    with v1:
        st.metric("Current Version", version.get("current_version", current_version))
    with v2:
        st.metric("New Version", version.get("new_version", target_version))
    with v3:
        st.metric("Change Type", version.get("change_type", "N/A"))

    st.markdown("### Updated Business Requirement")
    st.write(req.get("updated_business_requirement", ""))

    st.markdown("### Updated Functional Requirement")
    st.write(req.get("updated_functional_requirement", ""))

    st.markdown("### Updated Data Requirement")
    st.write(req.get("updated_data_requirement", ""))

    st.markdown("### Updated Acceptance Criteria")
    st.write(req.get("updated_acceptance_criteria", ""))

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("### Assumptions")
        st.warning(req.get("assumptions", ""))
    with col2:
        st.markdown("### Open Questions")
        st.error(req.get("open_questions", ""))

    st.markdown("### Version Change Summary")
    st.info(version.get("change_summary", ""))

    st.markdown("### Approval Required From")
    st.write(version.get("approval_required_from", ""))


def show_version_comparison(r):
    st.markdown("## 🔄 Version Comparison Engine")
    comparison = safe_dict(r.get("version_comparison", {}))

    st.info(comparison.get("summary", "Upload or paste current and new version notes to improve comparison accuracy."))

    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown("### Added")
        added = safe_list(comparison.get("added", []))
        if added:
            for item in added:
                st.success(item)
        else:
            st.caption("No added items identified.")

    with col2:
        st.markdown("### Modified")
        modified = safe_list(comparison.get("modified", []))
        if modified:
            for item in modified:
                st.warning(item)
        else:
            st.caption("No modified items identified.")

    with col3:
        st.markdown("### Removed")
        removed = safe_list(comparison.get("removed", []))
        if removed:
            for item in removed:
                st.error(item)
        else:
            st.caption("No removed items identified.")


def show_impact_lineage(r):
    st.markdown("## 🕸️ Intelligent Impact Lineage")

    impact = safe_dict(r.get("impact_analysis", {}))
    lineage = safe_list(r.get("intelligent_impact_lineage", []))
    if not lineage:
        lineage = build_lineage_from_impact(impact)

    if not lineage:
        st.info("No lineage impact was identified from the available context.")
        return

    st.markdown("This view shows how a requirement or technical change can flow across the data delivery chain.")

    html = '<div class="lineage-row">'
    for idx, item in enumerate(lineage):
        layer = item.get("layer", "Layer")
        component = item.get("component", "Component")
        risk = item.get("risk", "Not specified")
        impact_text = item.get("impact", "")

        html += f"""
        <div class="lineage-box">
            <div style="font-weight:700; font-size:14px;">{layer}</div>
            <div style="font-size:16px; margin-top:6px;">{component}</div>
            <div class="small-muted" style="margin-top:6px;">Risk: {risk}</div>
        </div>
        """
        if idx < len(lineage) - 1:
            html += '<div class="lineage-arrow">➜</div>'
    html += "</div>"

    st.markdown(html, unsafe_allow_html=True)

    st.markdown("### Lineage Details")
    for idx, item in enumerate(lineage, start=1):
        title = f"{idx}. {item.get('layer', 'Layer')} → {item.get('component', 'Component')}"
        with st.expander(title):
            st.write(f"**Impact:** {item.get('impact', '')}")
            st.write(f"**Risk:** {item.get('risk', '')}")
            st.write(f"**Recommended Action:** {item.get('recommended_action', '')}")


def show_impact_analysis(r):
    st.markdown("## 🏗️ Impact Analysis")
    impact = safe_dict(r.get("impact_analysis", {}))

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("### Impacted Tables")
        for item in safe_list(impact.get("impacted_tables", [])):
            st.write(f"• {item}")

        st.markdown("### Impacted Pipelines")
        for item in safe_list(impact.get("impacted_pipelines", [])):
            st.write(f"• {item}")

        st.markdown("### Impacted KPIs")
        for item in safe_list(impact.get("impacted_kpis", [])):
            st.write(f"• {item}")

    with col2:
        st.markdown("### Impacted Reports / Dashboards")
        for item in safe_list(impact.get("impacted_reports_dashboards", [])):
            st.write(f"• {item}")

        st.markdown("### Impacted Semantic Models")
        for item in safe_list(impact.get("impacted_semantic_models", [])):
            st.write(f"• {item}")

    st.markdown("### Lineage Impact Summary")
    st.info(impact.get("lineage_impact_summary", ""))

    st.markdown("### Engineering Impact")
    st.write(impact.get("engineering_impact", ""))

    st.markdown("### Analytics Impact")
    st.write(impact.get("analytics_impact", ""))

    st.markdown("### Estimated Effort")
    st.warning(impact.get("estimated_effort", ""))


def show_change_risk_intelligence(r):
    st.markdown("## ⚠️ Change Risk Intelligence")
    risk = safe_dict(r.get("change_risk_intelligence", {}))

    c1, c2, c3 = st.columns(3)
    with c1:
        st.metric("Deployment Risk Score", f"{risk.get('deployment_risk_score', 'N/A')}/100")
    with c2:
        st.metric("Delay Probability", f"{risk.get('delay_probability', 'N/A')}%")
    with c3:
        st.metric("Overall Risk Level", risk.get("overall_risk_level", "N/A"))

    st.markdown("### Risk Summary")
    st.warning(risk.get("risk_summary", "No risk summary returned."))

    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown("### Key Risk Drivers")
        for item in safe_list(risk.get("key_risk_drivers", [])):
            st.error(item)
    with col2:
        st.markdown("### Mitigation Plan")
        for item in safe_list(risk.get("risk_mitigation_plan", [])):
            st.success(item)
    with col3:
        st.markdown("### Approval Blockers")
        blockers = safe_list(risk.get("approval_blockers", []))
        if blockers:
            for item in blockers:
                st.warning(item)
        else:
            st.info("No major approval blockers identified.")


def show_risk_heatmap(r):
    st.markdown("## 🔥 Risk Heatmap")
    heatmap = safe_list(r.get("risk_heatmap", [])) or build_default_risk_heatmap(r)

    for item in heatmap:
        component = item.get("component", "Component")
        risk_level = get_risk_color_label(item.get("risk_level", "Not specified"))
        reason = item.get("reason", "")
        mitigation = item.get("mitigation", "")

        if risk_level == "High":
            st.error(f"**{component}** — {risk_level}\n\nReason: {reason}\n\nMitigation: {mitigation}")
        elif risk_level == "Medium":
            st.warning(f"**{component}** — {risk_level}\n\nReason: {reason}\n\nMitigation: {mitigation}")
        else:
            st.success(f"**{component}** — {risk_level}\n\nReason: {reason}\n\nMitigation: {mitigation}")


def show_governance_security(r):
    st.markdown("## 🔐 Governance & Security")
    gov = safe_dict(r.get("governance_security", {}))

    g1, g2 = st.columns(2)
    with g1:
        st.metric("Security Impact Level", gov.get("security_impact_level", "N/A"))
    with g2:
        st.metric("Governance Score", f"{r.get('governance_score', 'N/A')}/100")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("### Sensitive Data Detected")
        items = safe_list(gov.get("sensitive_data_detected", []))
        if items:
            for item in items:
                st.warning(item)
        else:
            st.caption("No sensitive fields identified from the provided context.")

        st.markdown("### PII Detected")
        items = safe_list(gov.get("pii_detected", []))
        if items:
            for item in items:
                st.error(item)
        else:
            st.caption("No PII identified from the provided context.")

        st.markdown("### Data Classification")
        for item in safe_list(gov.get("data_classification", [])):
            st.info(item)

    with col2:
        st.markdown("### Compliance Considerations")
        for item in safe_list(gov.get("compliance_considerations", [])):
            st.write(f"• {item}")

        st.markdown("### Security Recommendations")
        for item in safe_list(gov.get("security_recommendations", [])):
            st.success(item)

    st.markdown("### Access Control Impact")
    st.write(gov.get("access_control_impact", ""))

    st.markdown("### Data Ownership Updates")
    st.write(gov.get("data_ownership_updates", ""))

    st.markdown("### Audit Trail Required")
    st.info(gov.get("audit_trail_required", ""))


def show_cost_resources(r):
    st.markdown("## 💰 Cost & Resources")
    cost = safe_dict(r.get("cost_resource_impact", {}))

    st.metric("Cost Impact Level", cost.get("cost_impact_level", "N/A"))

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("### Snowflake Impact")
        st.write(cost.get("snowflake_impact", ""))

        st.markdown("### Azure ADF Impact")
        st.write(cost.get("azure_adf_impact", ""))

        st.markdown("### Fabric / Power BI Impact")
        st.write(cost.get("fabric_powerbi_impact", ""))

    with col2:
        st.markdown("### Storage Impact")
        st.write(cost.get("storage_impact", ""))

        st.markdown("### Resource Monitoring Notes")
        st.info(cost.get("resource_monitoring_notes", ""))

        st.markdown("### Capacity Forecast")
        st.warning(cost.get("capacity_forecast", ""))

    st.markdown("### Cost Optimization Recommendations")
    for item in safe_list(cost.get("cost_optimization_recommendations", [])):
        st.success(item)


def show_resource_forecast(r):
    st.markdown("## 📈 Resource Forecast")
    forecast = safe_dict(r.get("resource_forecast", {}))

    current_usage = forecast.get("current_utilization_percent", 72)
    projected_usage = forecast.get("projected_utilization_percent", 84)
    exhaustion_current = forecast.get("estimated_exhaustion_current", "Needs validation")
    exhaustion_projected = forecast.get("estimated_exhaustion_projected", "Needs validation")
    summary = forecast.get("forecast_summary", "Forecast is estimated from provided resource usage context and should be validated against platform monitoring data.")

    c1, c2 = st.columns(2)
    with c1:
        st.metric("Current Utilization", f"{current_usage}%")
        try:
            st.progress(min(max(int(current_usage), 0), 100) / 100)
        except Exception:
            pass
        st.caption(f"Estimated exhaustion: {exhaustion_current}")

    with c2:
        st.metric("Projected Utilization After Change", f"{projected_usage}%")
        try:
            st.progress(min(max(int(projected_usage), 0), 100) / 100)
        except Exception:
            pass
        st.caption(f"Estimated exhaustion: {exhaustion_projected}")

    st.markdown("### Forecast Summary")
    st.info(summary)


def show_test_cases(r):
    st.markdown("## 🧪 Test Cases")
    tests = safe_list(r.get("test_cases", []))

    if not tests:
        st.info("No test cases returned.")
    else:
        for i, test in enumerate(tests, start=1):
            with st.expander(f"Test {i}: {test.get('test_name', '')}"):
                st.write(f"**Type:** {test.get('test_type', '')}")
                st.write(f"**Description:** {test.get('description', '')}")
                st.write(f"**Expected Result:** {test.get('expected_result', '')}")


def show_jira_devops(r):
    st.markdown("## 🎫 Jira / DevOps Stories")
    stories = safe_list(r.get("jira_stories", []))

    st.info("Jira and Confluence direct API integration is not enabled in this version. Upload Jira/Confluence exports as CSV, PDF, DOCX or TXT for analysis.")

    if not stories:
        st.info("No Jira stories returned.")
    else:
        for i, story in enumerate(stories, start=1):
            with st.expander(f"{story.get('story_type', 'Story')} {i}: {story.get('title', '')}"):
                st.write(f"**Story Type:** {story.get('story_type', '')}")
                st.write(f"**User Story:** {story.get('user_story', '')}")

                st.markdown("**Acceptance Criteria:**")
                for ac in safe_list(story.get("acceptance_criteria", [])):
                    st.write(f"• {ac}")


def show_release_notes(r):
    st.markdown("## 📦 Release Notes & Action Plan")
    release = safe_dict(r.get("release_notes", {}))

    st.markdown("### Release Summary")
    st.info(release.get("release_summary", ""))

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("### Added")
        for item in safe_list(release.get("added", [])):
            st.success(item)

        st.markdown("### Modified")
        for item in safe_list(release.get("modified", [])):
            st.warning(item)

    with col2:
        st.markdown("### Impacted Components")
        for item in safe_list(release.get("impacted_components", [])):
            st.write(f"• {item}")

        st.markdown("### Known Risks")
        for item in safe_list(release.get("known_risks", [])):
            st.error(item)

    st.markdown("### Rollback Notes")
    st.write(release.get("rollback_notes", ""))

    st.markdown("### Action Plan")
    for item in safe_list(r.get("action_plan", [])):
        st.write(f"✅ {item}")


def show_download_report(r, project_name, change_title, current_version, target_version):
    report_text = build_markdown_report(
        r,
        project_name,
        change_title,
        current_version,
        target_version
    )

    st.download_button(
        label="Download ImpactIQ Report",
        data=report_text,
        file_name="impactiq_change_governance_report.md",
        mime="text/markdown"
    )


# --------------------------------------------------
# SIDEBAR
# --------------------------------------------------

with st.sidebar:
    st.header("⚙️ Project Setup")

    project_name = st.text_input("Project Name", value="Sales Analytics Modernization")
    current_version = st.text_input("Current Version", value="v1.0")
    target_version = st.text_input("Target Version", value="v1.1")

    business_area = st.selectbox(
        "Business Area",
        [
            "Sales", "Finance", "Marketing", "Operations", "HR",
            "Customer Service", "Healthcare", "Legal",
            "Enterprise Analytics", "Other"
        ]
    )

    priority = st.selectbox(
        "Priority",
        ["Low", "Medium", "High", "Critical"],
        index=2
    )

    deadline = st.date_input("Target Delivery Date", value=date.today())

    platform_stack = st.multiselect(
        "Technology Stack",
        [
            "Snowflake", "Azure Data Factory", "Azure Data Lake Storage",
            "Azure Synapse", "Microsoft Fabric", "Power BI",
            "Databricks", "dbt", "SQL Server", "Python", "Streamlit"
        ],
        default=["Snowflake", "Azure Data Factory", "Power BI"]
    )

    st.info("Use uploaded documents, manual context, or both.")


# --------------------------------------------------
# SAMPLE INPUTS
# --------------------------------------------------

sample_change = """Customer Master Data Modernization request:
Introduce Customer Hierarchy, Customer Segment and Region attributes into the Executive Sales Dashboard.
The business wants to analyze monthly revenue, sales volume, customer growth, and revenue concentration by hierarchy level, customer segment and region.
The change should support the next reporting cycle and must not expose restricted customer PII to unauthorized users."""

sample_requirement_doc = """Current requirement:
The Executive Sales Dashboard provides monthly revenue, sales volume, customer count and product-level performance.
Users can filter by date, product category and sales channel.
Dashboard access is restricted to sales leadership.

Current acceptance criteria:
- Dashboard should show monthly revenue.
- Dashboard should show sales volume.
- Dashboard should refresh daily.
- Only sales leadership should access the dashboard.
- Customer PII must not be exposed in executive reporting."""

sample_assets = """Current assets:
- Source CRM Customer table
- Source Customer Hierarchy reference table
- Source Sales Orders table
- ADF pipeline: PL_LOAD_CUSTOMER
- ADF pipeline: PL_LOAD_CUSTOMER_HIERARCHY
- ADF pipeline: PL_LOAD_SALES
- Snowflake table: RAW_CUSTOMER
- Snowflake table: RAW_CUSTOMER_HIERARCHY
- Snowflake table: RAW_SALES
- Snowflake view: VW_EXECUTIVE_SALES
- Power BI semantic model: Executive Sales Model
- Power BI report: Executive Sales Dashboard
- KPI layer: Revenue, Sales Volume, Customer Growth, Revenue Concentration"""

sample_resource_usage = """Current resource context:
- Snowflake warehouse usage is around 72% of monthly credit allocation.
- Average dashboard refresh time is 18 minutes.
- ADF pipelines run daily at 6 AM.
- Power BI dataset refresh is scheduled daily.
- Storage is growing by approximately 8% month over month.
- Current SLA requires dashboard refresh completion before 8 AM business review."""

sample_governance_policy = """Governance context:
- Customer email, phone, address and customer identifiers are considered PII.
- Sales revenue is confidential internal data.
- Executive dashboards should be restricted to leadership users only.
- Any new customer attribute must have owner approval.
- Any PII exposure requires masking, restricted access or exclusion from reporting.
- Changes to executive KPIs require business owner sign-off and audit trail."""

sample_current_version_doc = """Version v1.0:
Executive Sales Dashboard supports monthly revenue, sales volume, customer count, product category and sales channel filters.
Customer hierarchy, customer segment and region are not currently available as dashboard filters.
Revenue concentration by customer group is not currently tracked."""

sample_new_version_doc = """Version v1.1 target:
Add Customer Hierarchy, Customer Segment and Region filters.
Enable revenue, sales volume, customer growth and revenue concentration analysis by hierarchy level, customer segment and region.
Ensure executive dashboard access remains restricted and no customer PII is exposed."""

# --------------------------------------------------
# HOMEPAGE INPUTS
# --------------------------------------------------

st.markdown("## 1️⃣ Requirement Change")

change_title = st.text_input(
    "Change Title",
    value="Add Customer Segment and Region Analysis"
)

change_request = st.text_area(
    "Requirement Change Request",
    value=sample_change,
    height=140
)

st.markdown("## 2️⃣ Project Knowledge Hub")

upload_tab, manual_tab, version_tab = st.tabs(["📁 Upload Documents", "✍️ Manual Context", "🔄 Version Comparison"])

with upload_tab:
    st.markdown("### Upload Project Documents")

    uploaded_requirement_docs = st.file_uploader(
        "Upload BRD / FRD / Requirement Documents",
        type=["txt", "csv", "pdf", "docx"],
        accept_multiple_files=True
    )

    uploaded_data_docs = st.file_uploader(
        "Upload Data Dictionary / Mapping / Pipeline / Report Documents",
        type=["txt", "csv", "pdf", "docx", "xlsx"],
        accept_multiple_files=True
    )

    uploaded_cost_docs = st.file_uploader(
        "Upload Resource Usage / Cost / Capacity Reports",
        type=["txt", "csv", "pdf", "docx", "xlsx"],
        accept_multiple_files=True
    )

    uploaded_governance_docs = st.file_uploader(
        "Upload Governance / Security / Compliance Documents",
        type=["txt", "csv", "pdf", "docx"],
        accept_multiple_files=True
    )

    st.caption(
        "Supported formats: TXT, CSV, PDF, DOCX, XLSX. "
        "Jira and Confluence exports are supported through CSV, PDF, DOCX and TXT uploads. "
        "For best results, include BRD/FRD, mapping sheets, data dictionary, cost reports and governance policies."
    )

    st.markdown("### 🔗 Future Integrations")
    jira_key = st.text_input(
        "Jira Issue Key (Future Integration)",
        placeholder="DATA-123"
    )

    confluence_url = st.text_input(
        "Confluence Page URL (Future Integration)",
        placeholder="https://company.atlassian.net/wiki/..."
    )

with manual_tab:
    c1, c2 = st.columns(2)

    with c1:
        existing_requirement_doc = st.text_area(
            "Existing Requirement Documentation / BRD / FRD",
            value=sample_requirement_doc,
            height=260
        )

        existing_data_assets = st.text_area(
            "Existing Datasets / Pipelines / Reports",
            value=sample_assets,
            height=230
        )

    with c2:
        current_resource_usage = st.text_area(
            "Current Resource Usage / Cost Context",
            value=sample_resource_usage,
            height=230
        )

        governance_policy = st.text_area(
            "Governance / Security Policy Context",
            value=sample_governance_policy,
            height=260
        )

with version_tab:
    st.markdown("### Compare Current Version vs New Version")
    st.caption("Paste release notes, BRD versions, FRD versions, Jira exports or Confluence exports to improve the Version Comparison Engine.")

    col1, col2 = st.columns(2)
    with col1:
        current_version_doc = st.text_area(
            "Current Version Notes / Document Extract",
            value=sample_current_version_doc,
            height=260
        )
    with col2:
        new_version_doc = st.text_area(
            "New Version Notes / Document Extract",
            value=sample_new_version_doc,
            height=260
        )

uploaded_document_context = ""
uploaded_document_context += combine_uploaded_files(uploaded_requirement_docs, "Uploaded Requirement Documents")
uploaded_document_context += combine_uploaded_files(uploaded_data_docs, "Uploaded Data / Pipeline / Report Documents")
uploaded_document_context += combine_uploaded_files(uploaded_cost_docs, "Uploaded Resource / Cost Documents")
uploaded_document_context += combine_uploaded_files(uploaded_governance_docs, "Uploaded Governance / Security Documents")

with st.expander("Preview Uploaded Document Context"):
    st.text_area(
        "Extracted document context sent to ImpactIQ",
        value=uploaded_document_context,
        height=240
    )

# --------------------------------------------------
# MAIN ACTION
# --------------------------------------------------

st.markdown("## 3️⃣ Analyze Change")

if st.button("Analyze Requirement Change", type="primary"):
    has_uploaded_context = "No files uploaded." not in uploaded_document_context or len(uploaded_document_context.strip()) > 200

    if len(change_request.strip()) < 30:
        st.warning("Please enter a detailed requirement change request.")
    elif not has_uploaded_context and len(existing_requirement_doc.strip()) < 30:
        st.warning("Please upload documents or enter existing requirement documentation.")
    else:
        with st.spinner("ImpactIQ is analyzing requirement, lineage, risk, versions, governance, cost, testing and release readiness..."):
            try:
                result = call_cortex(
                    build_change_governance_prompt(
                        project_name,
                        current_version,
                        target_version,
                        business_area,
                        ", ".join(platform_stack),
                        change_title,
                        change_request,
                        existing_requirement_doc,
                        existing_data_assets,
                        current_resource_usage,
                        governance_policy,
                        uploaded_document_context,
                        current_version_doc,
                        new_version_doc,
                        jira_key,
                        confluence_url,
                        deadline.strftime("%d %B %Y"),
                        priority
                    )
                )
                st.session_state.change_result = result
            except Exception as e:
                st.error(f"Error: {e}")

# --------------------------------------------------
# RESULTS NAVIGATOR AND SELECTED VIEW
# --------------------------------------------------

if "change_result" in st.session_state:
    r = st.session_state.change_result

    st.markdown("---")
    st.markdown("### Quick Navigator")

    selected_section = st.radio(
        "Select a section to view",
        [
            "📊 Executive Summary",
            "📄 Requirement Update",
            "🕸️ Intelligent Impact Lineage",
            "⚠️ Change Risk Intelligence",
            "🔄 Version Comparison",
            "🏗️ Impact Analysis",
            "🔐 Governance & Security",
            "💰 Cost & Resources",
            "📈 Resource Forecast",
            "🔥 Risk Heatmap",
            "🧪 Test Cases",
            "🎫 Jira / DevOps Stories",
            "📦 Release Notes",
            "⬇️ Download Report"
        ],
        horizontal=True,
        key="navigator"
    )

    st.markdown("---")

    if selected_section == "📊 Executive Summary":
        show_executive_summary(r)
    elif selected_section == "📄 Requirement Update":
        show_requirement_update(r, current_version, target_version)
    elif selected_section == "🕸️ Intelligent Impact Lineage":
        show_impact_lineage(r)
    elif selected_section == "⚠️ Change Risk Intelligence":
        show_change_risk_intelligence(r)
    elif selected_section == "🔄 Version Comparison":
        show_version_comparison(r)
    elif selected_section == "🏗️ Impact Analysis":
        show_impact_analysis(r)
    elif selected_section == "🔐 Governance & Security":
        show_governance_security(r)
    elif selected_section == "💰 Cost & Resources":
        show_cost_resources(r)
    elif selected_section == "📈 Resource Forecast":
        show_resource_forecast(r)
    elif selected_section == "🔥 Risk Heatmap":
        show_risk_heatmap(r)
    elif selected_section == "🧪 Test Cases":
        show_test_cases(r)
    elif selected_section == "🎫 Jira / DevOps Stories":
        show_jira_devops(r)
    elif selected_section == "📦 Release Notes":
        show_release_notes(r)
    elif selected_section == "⬇️ Download Report":
        show_download_report(r, project_name, change_title, current_version, target_version)

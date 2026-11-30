"""
modules/ai/resume_latex_builder.py

CR-05: Completely rewritten to use Jinja2 templating with LaTeX-safe delimiters.

Architecture:
  1. AI generates a structured JSON dict of resume content (NOT raw LaTeX).
  2. Jinja2 renders main.tex from that structured data.
  3. Docker/XeLaTeX compiles the .tex to PDF.

This is more reliable than asking the AI to write raw LaTeX because:
  - LaTeX special characters (&, %, $, #, _) are escaped deterministically in Python.
  - The AI only needs to produce clean prose/text, not valid LaTeX syntax.
  - Template structure (preamble, section macros) is always preserved correctly.
  - Failures are caught early (JSON parse error) before any LaTeX compilation.
"""

import os
import re
import json
import subprocess
import textwrap
from modules.helpers import print_lg

try:
    from jinja2 import Environment, FileSystemLoader, select_autoescape
    JINJA2_AVAILABLE = True
except ImportError:
    JINJA2_AVAILABLE = False
    print_lg("[LaTeX] WARNING: jinja2 not installed. Run: uv add jinja2")

from modules.ai.openaiConnections import ai_completion


# ---------------------------------------------------------------------------
# LaTeX escape helper
# ---------------------------------------------------------------------------

_LATEX_ESCAPE_MAP = {
    '&': r'\&',
    '%': r'\%',
    '$': r'\$',
    '#': r'\#',
    '_': r'\_',
    '{': r'\{',
    '}': r'\}',
    '~': r'\textasciitilde{}',
    '^': r'\textasciicircum{}',
    '\\': r'\textbackslash{}',
}


def _escape_latex(text: str) -> str:
    """Escape LaTeX special characters in a plain text string."""
    if not text:
        return ""
    result = []
    for char in str(text):
        result.append(_LATEX_ESCAPE_MAP.get(char, char))
    return "".join(result)


def _escape_dict(obj):
    """
    Recursively escape LaTeX special characters in all string values
    of a dict/list structure returned by the AI.
    """
    if isinstance(obj, str):
        return _escape_latex(obj)
    if isinstance(obj, list):
        return [_escape_dict(item) for item in obj]
    if isinstance(obj, dict):
        return {k: _escape_dict(v) for k, v in obj.items()}
    return obj


# ---------------------------------------------------------------------------
# Jinja2 environment setup with LaTeX-safe delimiters
# ---------------------------------------------------------------------------

def _make_jinja_env(template_dir: str) -> "Environment":
    """
    Create a Jinja2 Environment with LaTeX-safe delimiters:
      Variables : \\VAR{...}
      Blocks    : \\BLOCK{...}
      Comments  : \\#{...}

    This avoids conflicts with LaTeX's own {{ and }} syntax.
    """
    env = Environment(
        loader=FileSystemLoader(template_dir),
        block_start_string=r'\BLOCK{',
        block_end_string='}',
        variable_start_string=r'\VAR{',
        variable_end_string='}',
        comment_start_string=r'\#{',
        comment_end_string='}',
        trim_blocks=True,
        autoescape=False,         # We handle escaping manually before rendering
    )
    return env


# ---------------------------------------------------------------------------
# AI prompt for structured JSON generation
# ---------------------------------------------------------------------------

_RESUME_JSON_PROMPT = """
You are an expert resume writer. Your task is to generate a structured JSON object
representing a tailored resume for the candidate, based on their profile and the job description.

IMPORTANT RULES:
1. Output ONLY valid JSON. No markdown fences, no explanations, no extra text.
2. Use plain text only — no LaTeX commands, no markdown syntax.
3. Tailor bullet points to highlight relevance to the job description.
4. Do NOT fabricate experience, skills, or qualifications not present in the user profile.
5. Keep bullet points concise (1-2 lines each). Use strong action verbs.

Required JSON schema:
{{
  "full_name": "string",
  "phone": "string",
  "email": "string",
  "linkedin_url": "string or empty",
  "website_url": "string or empty",
  "location": "string (e.g. City, State or Remote)",
  "summary": "string (2-3 sentences or empty for no summary)",
  "experience_list": [
    {{
      "company": "string",
      "role": "string",
      "start": "string (e.g. Jan 2022)",
      "end": "string (e.g. Present)",
      "location": "string",
      "bullets": ["string", "string", ...]
    }}
  ],
  "projects_list": [
    {{
      "name": "string",
      "start": "string",
      "end": "string",
      "bullets": ["string", ...]
    }}
  ],
  "education_list": [
    {{
      "institution": "string",
      "degree": "string",
      "start": "string",
      "end": "string",
      "location": "string",
      "details": ["string", ...]
    }}
  ],
  "skills_list": [
    {{
      "category": "string (e.g. Languages, Tools, Frameworks)",
      "items_str": "string (comma-separated)"
    }}
  ]
}}

---
JOB DESCRIPTION:
Company: {about_company}

{job_description}

---
CANDIDATE PROFILE:
{user_information_all}

---
Now output the JSON object only:
"""


# ---------------------------------------------------------------------------
# Main public functions
# ---------------------------------------------------------------------------

def generate_latex_resume_docker(
    client,
    job_description: str,
    about_company: str,
    user_information_all: str,
    template_path: str,
) -> str | None:
    """
    CR-05: Generate a tailored LaTeX resume PDF using Jinja2 + Docker/XeLaTeX.

    Steps:
      1. Ask AI to produce a structured JSON dict of resume content.
      2. Parse and validate the JSON.
      3. Escape all LaTeX special characters in text fields.
      4. Render main.tex using Jinja2 with LaTeX-safe delimiters.
      5. Validate basic LaTeX structure (balanced environments).
      6. Compile to PDF via Docker + XeLaTeX (two passes).

    Returns:
      str: Absolute path to the generated PDF, or None on failure.
    """
    print_lg("[LaTeX] Starting Jinja2 + Docker LaTeX resume generation...")

    if not JINJA2_AVAILABLE:
        print_lg("[LaTeX] ERROR: jinja2 is not installed. Run: uv add jinja2")
        return None

    if not os.path.exists(template_path):
        print_lg(f"[LaTeX] Template not found: {template_path}")
        return None

    template_dir = os.path.dirname(os.path.abspath(template_path))
    template_filename = os.path.basename(template_path)

    # --- Step 1: Ask AI for structured JSON ---
    prompt = _RESUME_JSON_PROMPT.format(
        job_description=job_description[:3000],
        about_company=about_company,
        user_information_all=user_information_all[:4000],
    )

    try:
        messages = [{"role": "user", "content": prompt}]
        response = ai_completion(client, messages, stream=False)
        if not response:
            print_lg("[LaTeX] AI returned empty response.")
            return None
    except Exception as e:
        print_lg(f"[LaTeX] AI call failed: {e}")
        return None

    # --- Step 2: Parse JSON ---
    # Strip any markdown code fences the AI may have added
    response = response.strip()
    match = re.search(r'```(?:json)?\s*(.*?)\s*```', response, re.DOTALL | re.IGNORECASE)
    if match:
        response = match.group(1).strip()
    # Try to find the first { ... } block
    json_start = response.find('{')
    json_end = response.rfind('}')
    if json_start != -1 and json_end != -1:
        response = response[json_start:json_end + 1]

    try:
        resume_data = json.loads(response)
    except json.JSONDecodeError as e:
        print_lg(f"[LaTeX] Failed to parse AI JSON response: {e}")
        print_lg(f"[LaTeX] Raw response (first 500 chars): {response[:500]}")
        return None

    # --- Step 3: Escape LaTeX special characters ---
    resume_data = _escape_dict(resume_data)

    # Ensure required fields exist with defaults
    resume_data.setdefault("summary", "")
    resume_data.setdefault("experience_list", [])
    resume_data.setdefault("projects_list", [])
    resume_data.setdefault("education_list", [])
    resume_data.setdefault("skills_list", [])
    resume_data.setdefault("linkedin_url", "")
    resume_data.setdefault("website_url", "")

    # Convert dicts to objects with attribute access for Jinja2 templates
    class DotDict(dict):
        """dict subclass that also allows attribute-style access."""
        def __getattr__(self, key):
            try:
                return self[key]
            except KeyError:
                return ""

    def to_dot(obj):
        if isinstance(obj, dict):
            return DotDict({k: to_dot(v) for k, v in obj.items()})
        if isinstance(obj, list):
            return [to_dot(i) for i in obj]
        return obj

    resume_data = to_dot(resume_data)

    # --- Step 4: Render Jinja2 template ---
    try:
        env = _make_jinja_env(template_dir)
        template = env.get_template(template_filename)
        rendered_tex = template.render(**resume_data)
    except Exception as e:
        print_lg(f"[LaTeX] Jinja2 rendering failed: {e}")
        return None

    # --- Step 5: Basic LaTeX structure validation ---
    begin_count = rendered_tex.count(r'\begin{')
    end_count = rendered_tex.count(r'\end{')
    if begin_count != end_count:
        print_lg(
            f"[LaTeX] WARNING: Unbalanced LaTeX environments "
            f"(\\begin: {begin_count}, \\end: {end_count}). PDF may not compile."
        )

    # --- Save .tex file — timestamped to avoid overwriting previous resumes ---
    output_dir = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "resume", "latex_output")
    )
    os.makedirs(output_dir, exist_ok=True)

    import time
    timestamp = int(time.time())
    safe_company = re.sub(r'[^\w]', '_', (about_company or "unknown"))[:25]
    base_name = f"resume_{safe_company}_{timestamp}"
    tex_file = os.path.join(output_dir, "tailored_resume.tex")          # used for Docker compilation
    pdf_file = os.path.join(output_dir, "tailored_resume.pdf")          # Docker always outputs this name
    archived_tex = os.path.join(output_dir, f"{base_name}.tex")
    archived_pdf = os.path.join(output_dir, f"{base_name}.pdf")

    with open(tex_file, "w", encoding="utf-8") as f:
        f.write(rendered_tex)
    print_lg(f"[LaTeX] Saved tailored .tex to {tex_file}")

    # --- Step 6: Docker compilation ---
    try:
        subprocess.run(["docker", "info"], check=True, capture_output=True, timeout=10)
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
        print_lg("[LaTeX] Docker is not running. Please start Docker Desktop to compile the PDF.")
        return None

    print_lg("[LaTeX] Checking for moss/xelatex Docker image...")
    img_check = subprocess.run(
        ["docker", "images", "-q", "moss/xelatex"],
        capture_output=True, text=True
    )
    if not img_check.stdout.strip():
        print_lg("[LaTeX] Pulling moss/xelatex Docker image (may take a few minutes)...")
        subprocess.run(["docker", "pull", "moss/xelatex"], check=True)

    docker_vol = output_dir.replace("\\", "/")
    cmd = [
        "docker", "run", "--rm",
        "-v", f"{docker_vol}:/workdir",
        "moss/xelatex",
        "xelatex", "-interaction=nonstopmode", "tailored_resume.tex"
    ]

    try:
        print_lg("[LaTeX] First compilation pass...")
        result1 = subprocess.run(cmd, cwd=output_dir, capture_output=True, timeout=120)
        if result1.returncode != 0:
            err = result1.stdout.decode("utf-8", errors="ignore")[-2000:]
            print_lg(f"[LaTeX] First pass errors:\n{err}")

        # Second pass only if .aux file exists (for cross-references)
        aux_file = os.path.join(output_dir, "tailored_resume.aux")
        if os.path.exists(aux_file):
            print_lg("[LaTeX] Second compilation pass (cross-references)...")
            subprocess.run(cmd, cwd=output_dir, capture_output=True, timeout=120)

        if os.path.exists(pdf_file):
            print_lg(f"[LaTeX] Successfully compiled PDF: {pdf_file}")
            # Archive a timestamped copy so previous resumes are preserved
            import shutil
            shutil.copy2(tex_file, archived_tex)
            shutil.copy2(pdf_file, archived_pdf)
            print_lg(f"[LaTeX] Archived as: {archived_pdf}")
            return archived_pdf   # Return the unique path, not the generic one
        else:
            print_lg("[LaTeX] PDF not found after compilation. Check the .tex file for errors.")
            return None

    except subprocess.TimeoutExpired:
        print_lg("[LaTeX] Docker compilation timed out (>120s). Check if Docker is running properly.")
        return None
    except subprocess.CalledProcessError as e:
        stdout = e.stdout.decode("utf-8", errors="ignore") if e.stdout else ""
        stderr = e.stderr.decode("utf-8", errors="ignore") if e.stderr else ""
        err_msg = (stderr.strip() or stdout.strip() or str(e))[-1500:]
        print_lg(f"[LaTeX] Docker compilation failed:\n{err_msg}")
        return None
    except Exception as e:
        print_lg(f"[LaTeX] Unexpected compilation error: {e}")
        return None


def generate_rendercv_resume(
    client,
    job_description: str,
    about_company: str,
    user_information_all: str,
) -> str | None:
    """
    Generates a RenderCV compliant YAML file tailored for the job,
    and calls `rendercv render` to produce the PDF.
    Saves a timestamped archive copy so prior resumes are never overwritten.
    """
    print_lg("[RenderCV] Generating tailored RenderCV YAML resume...")

    prompt_file = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "prompt", "rendercv_system.txt")
    )
    if os.path.exists(prompt_file):
        with open(prompt_file, "r", encoding="utf-8") as f:
            system_prompt = f.read()
    else:
        system_prompt = "You are an expert resume writer. Generate a valid RenderCV YAML file."

    prompt = f"""{system_prompt}

---
CRITICAL DIRECTIVE — WORK EXPERIENCE vs. PROJECTS:
1. If CANDIDATE_INFO does not explicitly state formal employment at a real company, DO NOT generate an `experience` section at all.
2. DO NOT fabricate company names (e.g., Acme, Tech Solutions, Freelance) and DO NOT convert academic/personal projects into `ExperienceEntry` (`company`, `position`).
3. If the candidate is a student/fresher or only has project work, omit `experience` entirely and list all projects under `projects` (`NormalEntry`). Having `education -> projects -> skills` is 100% correct and preferred.

CANDIDATE_INFO:
{user_information_all}

JOB_DESCRIPTION:
Company: {about_company}

{job_description}

PREFERENCES:
- Theme: classic
- Language: english
---
"""

    try:
        messages = [{"role": "user", "content": prompt}]
        response = ai_completion(client, messages, stream=False)

        if not response:
            return None

        # Strip potential markdown code block markers robustly
        match = re.search(r'```(?:yaml)?\n(.*?)\n```', response, re.DOTALL | re.IGNORECASE)
        if match:
            response = match.group(1)
        else:
            response = response.replace("```yaml", "").replace("```", "").strip()

        output_dir = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..", "resume", "rendercv_output")
        )
        os.makedirs(output_dir, exist_ok=True)

        # Build a timestamped base name for archiving
        import time, shutil
        timestamp = int(time.time())
        safe_company = re.sub(r'[^\w]', '_', (about_company or "unknown"))[:25]
        base_name = f"resume_{safe_company}_{timestamp}"

        # Clean previous PDF artifacts to prevent os.walk from grabbing an old file
        for root, dirs, files in os.walk(output_dir):
            for file in files:
                if file.endswith(".pdf") and not file.startswith("resume_"):
                    try:
                        os.remove(os.path.join(root, file))
                    except Exception:
                        pass

        yaml_file = os.path.join(output_dir, "tailored_resume.yaml")
        archived_yaml = os.path.join(output_dir, f"{base_name}.yaml")

        with open(yaml_file, "w", encoding="utf-8") as f:
            f.write(response)
        # Save an archived copy of the source YAML
        shutil.copy2(yaml_file, archived_yaml)
        print_lg(f"[RenderCV] Saved YAML to {yaml_file} (archived: {archived_yaml}). Rendering...")

        cmd = ["uv", "run", "rendercv", "render", "tailored_resume.yaml"]
        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
        subprocess.run(cmd, cwd=output_dir, check=True, capture_output=True, env=env)

        # Find the generated PDF and archive a timestamped copy
        for root, dirs, files in os.walk(output_dir):
            for file in files:
                if file.endswith(".pdf") and not file.startswith("resume_"):
                    pdf_path = os.path.join(root, file)
                    archived_pdf = os.path.join(output_dir, f"{base_name}.pdf")
                    shutil.copy2(pdf_path, archived_pdf)
                    print_lg(f"[RenderCV] Successfully rendered PDF: {pdf_path}")
                    print_lg(f"[RenderCV] Archived as: {archived_pdf}")
                    return archived_pdf   # Return unique path

        return None

    except subprocess.CalledProcessError as e:
        stderr = e.stderr.decode("utf-8", errors="ignore") if e.stderr else str(e)
        print_lg(f"[RenderCV] Rendering failed. Ensure rendercv is installed. Error: {stderr}")
        return None
    except Exception as e:
        print_lg(f"[RenderCV] Error in RenderCV generation: {e}")
        return None

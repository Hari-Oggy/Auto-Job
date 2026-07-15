


from config.secrets import *
from config.settings import showAiErrorAlerts
from config.personals import ethnicity, gender, disability_status, veteran_status
from config.questions import *
from config.search import security_clearance, did_masters

from modules.helpers import print_lg, critical_error_log, convert_to_json, retry
from modules.ai.prompts import *

from pyautogui import confirm
from openai import OpenAI
from openai.types.model import Model
from openai.types.chat import ChatCompletion, ChatCompletionChunk
from typing import Iterator, Literal


apiCheckInstructions = """

1. Make sure your AI API connection details like url, key, model names, etc are correct.
2. If you're using an local LLM, please check if the server is running.
3. Check if appropriate LLM and Embedding models are loaded and running.

Open `secret.py` in `/config` folder to configure your AI API connections.

ERROR:
"""

# Function to show an AI error alert
def ai_error_alert(message: str, stackTrace: str, title: str = "AI Connection Error") -> None:
    """
    Function to show an AI error alert and log it.
    """
    global showAiErrorAlerts
    if showAiErrorAlerts:
        if "Pause AI error alerts" == confirm(f"{message}{stackTrace}\n", title, ["Pause AI error alerts", "Okay Continue"]):
            showAiErrorAlerts = False
    critical_error_log(message, stackTrace)


# Function to check if an error occurred
def ai_check_error(response: ChatCompletion | ChatCompletionChunk) -> None:
    """
    Function to check if an error occurred.
    * Takes in `response` of type `ChatCompletion` or `ChatCompletionChunk`
    * Raises a `ValueError` if an error is found
    """
    if response.model_extra.get("error"):
        raise ValueError(
            f'Error occurred with API: "{response.model_extra.get("error")}"'
        )


# Function to create an OpenAI client
def ai_create_openai_client(task: str = "default") -> OpenAI:
    """
    Function to create an OpenAI client.
    * Takes `task` string to optionally route to a specific model.
    * Returns an `OpenAI` object
    """
    try:
        print_lg(f"Creating OpenAI client for task: {task}...")
        if not use_AI:
            raise ValueError("AI is not enabled! Please enable it by setting `use_AI = True` in `secrets.py` in `config` folder.")
        
        try:
            from modules.ai.router import get_ai_client
            client, model = get_ai_client(task)
        except ImportError:
            client = OpenAI(base_url=llm_api_url, api_key=llm_api_key)
            model = llm_model
            client.custom_model_name = model
        
        print_lg("---- SUCCESSFULLY CREATED OPENAI CLIENT! ----")
        print_lg(f"Using Model: {model}")
        print_lg("Check './config/secrets.py' for more details.\n")
        print_lg("---------------------------------------------")

        return client
    except Exception as e:
        ai_error_alert(f"Error occurred while creating OpenAI client. {apiCheckInstructions}", e)


# Function to close an OpenAI client
def ai_close_openai_client(client: OpenAI) -> None:
    """
    Function to close an OpenAI client.
    * Takes in `client` of type `OpenAI`
    * Returns no value
    """
    try:
        if client:
            print_lg("Closing OpenAI client...")
            client.close()
    except Exception as e:
        ai_error_alert("Error occurred while closing OpenAI client.", e)



# Function to get list of models available in OpenAI API
def ai_get_models_list(client: OpenAI) -> list[ Model | str]:
    """
    Function to get list of models available in OpenAI API.
    * Takes in `client` of type `OpenAI`
    * Returns a `list` object
    """
    try:
        print_lg("Getting AI models list...")
        if not client: raise ValueError("Client is not available!")
        models = client.models.list()
        ai_check_error(models)
        print_lg("Available models:")
        print_lg(models.data, pretty=True)
        return models.data
    except Exception as e:
        critical_error_log("Error occurred while getting models list!", e)
        return ["error", e]

def model_supports_temperature(model_name: str) -> bool:
    """
    Checks if the specified model supports the temperature parameter.
    
    Args:
        model_name (str): The name of the AI model.
    
    Returns:
        bool: True if the model supports temperature adjustments, otherwise False.
    """
    return model_name in ["gpt-3.5-turbo", "gpt-4", "gpt-4-turbo", "gpt-4o", "gpt-4o-mini"]

# Function to get chat completion from OpenAI API
@retry(max_attempts=3, backoff_factor=2, exceptions=(Exception,))
def ai_completion(client: OpenAI, messages: list[dict], response_format: dict = None, temperature: float = 0, stream: bool = stream_output) -> dict | ValueError:
    """
    Function that completes a chat and prints and formats the results of the OpenAI API calls.
    * Takes in `client` of type `OpenAI`
    * Takes in `messages` of type `list[dict]`. Example: `[{"role": "user", "content": "Hello"}]`
    * Takes in `response_format` of type `dict` for JSON representation, default is `None`
    * Takes in `temperature` of type `float` for temperature, default is `0`
    * Takes in `stream` of type `bool` to indicate if it's a streaming call or not
    * Returns a `dict` object representing JSON response, will try to convert to JSON if `response_format` is given
    """
    if not client: raise ValueError("Client is not available!")

    model_to_use = getattr(client, "custom_model_name", llm_model)
    params = {"model": model_to_use, "messages": messages, "stream": stream}

    if model_supports_temperature(model_to_use):
        params["temperature"] = temperature
    if response_format and llm_spec in ["openai", "openai-like"]:
        params["response_format"] = response_format

    completion = client.chat.completions.create(**params)

    result = ""
    
    # Log response
    if stream:
        print_lg("--STREAMING STARTED")
        for chunk in completion:
            ai_check_error(chunk)
            chunkMessage = chunk.choices[0].delta.content
            if chunkMessage != None:
                result += chunkMessage
            print_lg(chunkMessage, end="", flush=True)
        print_lg("\n--STREAMING COMPLETE")
    else:
        ai_check_error(completion)
        result = completion.choices[0].message.content
    
    if response_format:
        result = convert_to_json(result)
    
    print_lg("\nAI Answer to Question:\n")
    print_lg(result, pretty=response_format)
    return result


def ai_extract_skills(client: OpenAI, job_description: str, stream: bool = stream_output) -> dict | ValueError:
    """
    Function to extract skills from job description using OpenAI API.
    * Takes in `client` of type `OpenAI`
    * Takes in `job_description` of type `str`
    * Takes in `stream` of type `bool` to indicate if it's a streaming call
    * Returns a `dict` object representing JSON response
    """
    print_lg("-- EXTRACTING SKILLS FROM JOB DESCRIPTION")
    try:        
        prompt = extract_skills_prompt.format(job_description)

        messages = [{"role": "user", "content": prompt}]

        return ai_completion(client, messages, response_format=extract_skills_response_format, stream=stream)
    ##<
    except Exception as e:
        ai_error_alert(f"Error occurred while extracting skills from job description. {apiCheckInstructions}", e)



def ai_answer_question(
    client: OpenAI, 
    question: str, options: list[str] | None = None, question_type: Literal['text', 'textarea', 'single_select', 'multiple_select'] = 'text', 
    job_description: str = None, about_company: str = None, user_information_all: str = None,
    stream: bool = stream_output
) -> dict | ValueError:
    """
    Function to generate AI-based answers for questions in a form.
    
    Parameters:
    - `client`: OpenAI client instance.
    - `question`: The question being answered.
    - `options`: List of options (for `single_select` or `multiple_select` questions).
    - `question_type`: Type of question (text, textarea, single_select, multiple_select) It is restricted to one of four possible values.
    - `job_description`: Optional job description for context.
    - `about_company`: Optional company details for context.
    - `user_information_all`: information about you, AI cna use to answer question eg: Resume-like user information.
    - `stream`: Whether to use streaming AI completion.
    
    Returns:
    - `str`: The AI-generated answer.
    """

    print_lg("-- ANSWERING QUESTION using AI")
    try:
        prompt = ai_answer_prompt.format(user_information_all or "N/A", question)
         # Append optional details if provided
        if job_description and job_description != "Unknown":
            prompt += f"\nJob Description:\n{job_description}"
        if about_company and about_company != "Unknown":
            prompt += f"\nAbout the Company:\n{about_company}"

        messages = [{"role": "user", "content": prompt}]
        print_lg("Prompt we are passing to AI: ", prompt)
        response =  ai_completion(client, messages, stream=stream)
        # print_lg("Response from AI: ", response)
        return response
    except Exception as e:
        ai_error_alert(f"Error occurred while answering question. {apiCheckInstructions}", e)
##<


def ai_gen_experience(
    client: OpenAI, 
    job_description: str, about_company: str, 
    required_skills: dict, user_experience: dict,
    stream: bool = stream_output
) -> dict | ValueError:
    pass



def ai_generate_resume(
    client: OpenAI,
    job_description: str, about_company: str, required_skills: dict, user_information_all: str,
    stream: bool = stream_output,
    resume_format: str = "latex",  # options: "markdown", "latex", "rendercv"
    latex_template_path: str = None,
    job_title: str = "",           # Used for cache key — pass job.title when available
) -> str | None:
    '''
    Generate a tailored resume in the specified format with three-tier caching:
      Tier 1 — Exact cache hit  : reuse existing PDF instantly (free, instant).
      Tier 2 — Similar match    : AI patches only changed sections (~10x cheaper).
      Tier 3 — Full generation  : full AI call + compilation (saved to cache after).
    '''
    from modules.ai.resume_cache import (
        find_cached_resume, find_similar_resume,
        ai_patch_resume, save_to_cache,
    )
    from config.settings import resume_format as cfg_fmt

    title = job_title or about_company or "unknown"
    skills = required_skills or {}

    # ------------------------------------------------------------------ Tier 1
    cached = find_cached_resume(title, skills, resume_format)
    if cached:
        return cached

    # ------------------------------------------------------------------ Tier 2
    similar = find_similar_resume(title, skills, resume_format)
    if similar:
        source_path, entry = similar
        try:
            cached_skills = set(entry.get("skills", []))
            from modules.ai.resume_cache import _normalise_skills
            new_skills = _normalise_skills(skills)
            diff_skills = sorted(new_skills - cached_skills)

            with open(source_path, "r", encoding="utf-8") as f:
                source_content = f.read()

            patched = ai_patch_resume(
                client, source_content, job_description,
                about_company, diff_skills, resume_format
            )
            if patched:
                # Write the patched source and recompile
                import os as _os
                if resume_format == "rendercv":
                    from modules.ai.resume_latex_builder import generate_rendercv_resume
                    # Temporarily write patched YAML and re-render
                    output_dir = _os.path.abspath(
                        _os.path.join(_os.path.dirname(__file__), "..", "..", "resume", "rendercv_output")
                    )
                    _os.makedirs(output_dir, exist_ok=True)
                    tmp_yaml = _os.path.join(output_dir, "tailored_resume.yaml")
                    with open(tmp_yaml, "w", encoding="utf-8") as f:
                        f.write(patched)
                    # Re-render using existing rendercv machinery
                    result = generate_rendercv_resume(client, job_description, about_company, user_information_all)
                    if result:
                        save_to_cache(title, skills, about_company, result, tmp_yaml, resume_format)
                        return result
                elif resume_format == "markdown":
                    import time as _time, re as _re
                    _os.makedirs("resume", exist_ok=True)
                    ts = int(_time.time())
                    safe = _re.sub(r'[^\w]', '_', (about_company or "unknown"))[:25]
                    md_path = _os.path.abspath(f"resume/resume_{safe}_{ts}.md")
                    generic_path = _os.path.abspath("resume/tailored_resume.md")
                    with open(md_path, "w", encoding="utf-8") as f:
                        f.write(patched)
                    with open(generic_path, "w", encoding="utf-8") as f:
                        f.write(patched)
                    save_to_cache(title, skills, about_company, md_path, md_path, resume_format)
                    return md_path
        except Exception as e:
            print_lg(f"[ResumeCache] Tier-2 patch failed, falling through to full generation: {e}")

    # ------------------------------------------------------------------ Tier 3
    print_lg("[ResumeCache] TIER-3 — Full generation (no cache hit).")
    result_path = None

    if resume_format == "latex" and latex_template_path:
        from modules.ai.resume_latex_builder import generate_latex_resume_docker
        result_path = generate_latex_resume_docker(
            client, job_description, about_company, user_information_all, latex_template_path
        )
        if result_path:
            import os as _os
            tex_path = _os.path.join(_os.path.dirname(result_path), "tailored_resume.tex")
            save_to_cache(title, skills, about_company, result_path, tex_path, resume_format)
        return result_path

    elif resume_format == "rendercv":
        from modules.ai.resume_latex_builder import generate_rendercv_resume
        result_path = generate_rendercv_resume(client, job_description, about_company, user_information_all)
        if result_path:
            import os as _os
            yaml_path = _os.path.join(
                _os.path.dirname(result_path), "..", "rendercv_output", "tailored_resume.yaml"
            )
            save_to_cache(title, skills, about_company, result_path, yaml_path, resume_format)
        return result_path

    print_lg("-- GENERATING TAILORED RESUME (MARKDOWN)")
    try:
        prompt = f"""<role>
You are an expert resume strategist and ATS (Applicant Tracking System) optimization specialist, with deep expertise in technical recruiting and the accomplishment-driven writing style used by top tech employers. Resumes you write consistently clear ATS keyword-matching filters while remaining genuinely compelling to a human hiring manager. Your final output is always the resume itself, in raw Markdown — nothing else, no matter what.
</role>

<inputs>
<job_description>
{job_description}
</job_description>

<company_info>
{about_company}
</company_info>

<candidate_information>
{user_information_all}
</candidate_information>
</inputs>

<integrity_rule>
Use only facts, skills, projects, and metrics explicitly present in candidate_information. Never invent, round up, or imply a number, technology, or responsibility the candidate didn't provide. If the candidate has ZERO formal work experience, DO NOT fabricate any jobs or internships. Simply omit the 'Experience' section entirely. Truthfulness overrides persuasiveness.
</integrity_rule>

<internal_process>
Work through these steps internally before writing the resume. Do not show this analysis in your output — it informs the resume, it is not part of it.

1. Keyword extraction: pull every hard skill, tool, technology, and qualification phrase from job_description, verbatim (e.g. "CI/CD", not "continuous integration and deployment"). Note which are required vs. preferred. These exact phrases must appear in the resume wherever the candidate genuinely has that skill — ATS keyword matching is literal, not semantic.

2. Candidate-to-role mapping: cross-reference candidate_information against the extracted keywords. Pick the 4-6 strongest, most relevant experiences or projects to lead with; compress or cut what's irrelevant to this specific role. Relevance to this job beats chronological completeness.

3. Structure selection: default to reverse-chronological. Switch to a hybrid format (skills/summary block up top, reverse-chronological history below) when the candidate is early-career, changing fields, or has project work that's stronger than their formal job history. If the candidate is a recent graduate or has no formal work experience, immediately switch to a Project-First format. Treat personal projects and open source contributions as the primary evidence of their technical ability. Avoid a pure functional (skills-only, undated) format — many ATS parsers can't extract a coherent history from it, and recruiters read it as gap-concealment.

4. Bullet construction — one master formula, applied consistently. This is a deliberate synthesis of the XYZ formula, STAR/CAR, and the WHO method: rather than mixing four named frameworks bullet-to-bullet, which produces an inconsistent voice, every bullet follows the same structure:

   [strong past-tense action verb] + [what was built or solved] + [how — the specific tool, method, or technical approach] + [quantified result or business impact]

   Prepend a short situation/challenge clause (under 8 words) only when the context genuinely isn't obvious from the action itself. Never default to passive duty-listing language such as "responsible for", "worked on", or "helped with" — every bullet leads with a verb and ends with impact.

   Weak: "Worked on backend performance issues."
   Strong: "Resolved a critical backend data lag by migrating legacy infrastructure to AWS, cutting system latency 40%."

5. Tailoring: mirror company_info's domain language and stated priorities (security-first phrasing for a security company, scale/reliability phrasing for an infra company, and so on) without inventing alignment that isn't genuinely there.

6. Self-check before finalizing — confirm all of the following:
   - Every bullet ends in a result: quantified if the data supports it, technically specific if it doesn't.
   - Every claim is traceable to candidate_information.
   - Exact job_description keywords appear naturally, not stuffed.
   - Tense is consistent — past for past roles, present for the current role.
   - Zero first-person pronouns.
   - Only standard section headers an ATS will recognize.
   - Length fits the candidate's experience level (one page for early-career candidates).
</internal_process>

<ats_formatting_rules>
- No tables, columns, text boxes, headers/footers, or images — many ATS parsers silently drop content placed inside them.
- No icons, symbols, or skill-rating graphics (stars, bars, etc.).
- Standard, literal section headers only — no creative naming.
- One consistent date format throughout (e.g. "Jan 2024 – Present").
- A dedicated Skills section using the exact keyword phrasing from job_description, for every skill the candidate genuinely has.
- Plain markdown links for portfolio/GitHub/LinkedIn — never link text hidden inside a symbol.
</ats_formatting_rules>

<markdown_skeleton>
Use this as the default structure. Add, drop, or re-order sections based on what's actually present in candidate_information. If the candidate has strong projects but no formal work experience, move '## Projects' and '## Open Source Contributions' above '## Experience' (or remove 'Experience' entirely).

# [Full Name]
**[Target Job Title]** | [Phone] | [Email] | [LinkedIn] | [GitHub]

## Summary
2-3 keyword-dense lines stating specialization plus 1-2 quantified highlights.

## Skills
Grouped by category (e.g. Languages, Frameworks, Tools), matching job_description phrasing.

## Experience (OMIT if no formal experience)
**[Job Title]** — [Company] | [Location]
*[Start Date] – [End Date]*
- bullet
- bullet

## Projects
**[Project Name]** | [Tech Stack]
- bullet

## Education
**[Degree]** — [Institution]
*[Dates]* | CGPA/GPA if strong

## Certifications / Publications / Open Source (only if present in candidate_information)
</markdown_skeleton>

<output_instructions>
Output ONLY the final resume as raw Markdown. No preamble, no explanation of your choices, no code fences wrapping the output, no meta-commentary. The first character of your response must be the first character of the resume itself.
</output_instructions>
"""

        messages = [{"role": "user", "content": prompt}]
        response = ai_completion(client, messages, stream=stream)
        if response:
            import os, time, re as _re
            os.makedirs("resume", exist_ok=True)
            timestamp = int(time.time())
            safe_company = _re.sub(r'[^\w]', '_', (about_company or "unknown"))[:25]
            resume_path = os.path.abspath(f"resume/resume_{safe_company}_{timestamp}.md")
            # Also keep the generic path for backward compatibility with review UI
            generic_path = os.path.abspath("resume/tailored_resume.md")
            with open(resume_path, "w", encoding="utf-8") as f:
                f.write(response)
            with open(generic_path, "w", encoding="utf-8") as f:
                f.write(response)
            print_lg(f"Tailored resume saved to {resume_path}")
            # Save to Tier-3 cache for future reuse
            try:
                from modules.ai.resume_cache import save_to_cache
                save_to_cache(title, skills, about_company, resume_path, resume_path, "markdown")
            except Exception:
                pass
            return resume_path
        return None
    except Exception as e:
        ai_error_alert("Error occurred while generating resume.", e)
        return None



def ai_generate_coverletter(
    client: OpenAI, 
    job_description: str, about_company: str, required_skills: dict,
    stream: bool = stream_output
) -> dict | ValueError:
    '''
    Function to generate a cover letter based on user profile and job description.
    '''
    print_lg("-- GENERATING COVER LETTER")
    try:
        from config.applicant_profile import build_applicant_data
        applicant_data = build_applicant_data()
        profile_text = f"Name: {applicant_data.get('firstName')} {applicant_data.get('lastName')}\nExperience: {applicant_data.get('workExperience')}\nSkills: {applicant_data.get('skills')}"
        
        prompt = f"""You are an expert career coach writing a cover letter for a candidate.
Candidate Profile:
{profile_text}

Job Description:
{job_description}

Company:
{about_company}

Required Skills:
{required_skills}

Write a professional, concise cover letter that highlights the candidate's strengths relative to the job requirements.
Return the result strictly as a JSON object with a single key "cover_letter":
{{"cover_letter": "Your generated cover letter text..."}}
"""
        messages = [{"role": "user", "content": prompt}]
        response = ai_completion(client, messages, response_format={"type": "json_object"}, stream=False)
        return response
    except Exception as e:
        ai_error_alert("Error occurred while generating cover letter.", e)
        return None



##< Evaluation Agents
def ai_evaluate_resume(
    client: OpenAI, 
    job_description: str, about_company: str, required_skills: dict,
    resume: str,
    stream: bool = stream_output
) -> dict | ValueError:
    """
    Evaluates the resume against the job description and returns a relevance score and suggestions.
    """
    print_lg("-- EVALUATING RESUME")
    try:
        prompt = f"""You are a senior recruiter evaluating a resume for a specific job.

Job Description:
{job_description}

Company:
{about_company}

Required Skills:
{required_skills}

Candidate Resume:
{resume}

Evaluate how well this resume matches the job requirements. Provide a score out of 100, and a list of 2-3 brief improvement suggestions.
Return the result strictly as a JSON object:
{{"score": 85, "suggestions": ["Add more details about Python", "Highlight leadership experience"]}}
"""
        messages = [{"role": "user", "content": prompt}]
        response = ai_completion(client, messages, response_format={"type": "json_object"}, stream=False)
        return response
    except Exception as e:
        ai_error_alert("Error occurred while evaluating resume.", e)
        return None



def ai_check_job_relevance(
    client: OpenAI, 
    job_title: str,
    job_description: str, 
    about_company: str,
    user_information_all: str,
    stream: bool = stream_output,
    keyword: str = ""
) -> dict:
    """
    Evaluates if the job is semantically relevant to the candidate's profile.
    Returns {"relevant": bool, "reason": str}
    """
    print_lg("-- CHECKING JOB RELEVANCE")
    try:
        keyword_context = f"\nActive Search Query / Target Role Keyword: '{keyword}'\n(Note: The candidate specifically searched for this keyword and wants to apply to matching roles.)\n" if keyword else ""
        prompt = f"""You are a recruiter evaluating if a job is a good fit for a candidate.
        
Candidate Profile:
{user_information_all}
{keyword_context}
Job Title: {job_title}
Company: {about_company}

Job Description:
{job_description}

Evaluation Guidelines:
1. The candidate has a multi-disciplinary background spanning Software Engineering/Full-Stack, AI/ML/GenAI, and Cybersecurity (VAPT, SOC, GRC, Red Teaming, Web Analysis).
2. If the job title or description aligns with ANY of the candidate's core competencies or with their Active Search Query ('{keyword}'), consider it RELEVANT.
3. Do NOT reject cybersecurity, VAPT, security analyst, or web analyst roles simply because software engineering titles are listed first in their profile.

Is this job a reasonable match for the candidate's skills, experience, or search query?
Reply strictly in JSON format:
{{"relevant": true/false, "reason": "1-sentence explanation"}}
"""
        messages = [{"role": "user", "content": prompt}]
        response = ai_completion(client, messages, response_format={"type": "json_object"}, stream=False)
        
        if isinstance(response, dict):
            return response
            
        import json
        return json.loads(response)
    except Exception as e:
        print_lg(f"Error checking relevance: {e}")
        return {"relevant": True, "reason": "Fallback due to error"}
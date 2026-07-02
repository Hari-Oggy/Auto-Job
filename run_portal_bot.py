import os
import sys
import asyncio
import re
import tkinter as tk
from tkinter import scrolledtext, messagebox
import subprocess

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from modules.open_chrome import driver, wait
from plugins.base import ApplyType
from plugins.technopark.plugin import TechnoparkPlugin
from plugins.infopark.plugin import InfoparkPlugin
from modules.email_sender import send_job_application_email
from modules.helpers import print_lg
from config.search import search_terms
from config.search import search_terms
from config.questions import cover_letter as static_cover_letter, default_resume_path, years_of_experience, user_information_all
from config.personals import *
from config.secrets import use_AI
from config.settings import resume_format, resume_strategy

# AI imports if enabled
if use_AI:
    from modules.ai.openaiConnections import ai_create_openai_client, ai_answer_question, ai_close_openai_client, ai_generate_resume

def extract_min_experience(text: str) -> int:
    """Extracts minimum years of experience from text."""
    if not text: return 0
    # Matches patterns like "2 Years", "3-5 years", "2+ years", "4 to 6 yrs"
    match = re.search(r'(\d+)\s*(?:-|to|\+)?\s*(?:\d+)?\s*(?i:years?|yrs?)', text)
    if match:
        return int(match.group(1))
    return 0

def review_and_edit_email(to_email: str, subject: str, body: str, resume_path: str, resume_format: str = None) -> dict:
    """
    Pops up a Tkinter UI for the user to review and edit the generated email and resume before sending.
    Returns a dictionary with 'action' (send/skip/draft), 'subject', and 'body'.
    """
    result = {'action': 'skip', 'subject': subject, 'body': body}

    root = tk.Tk()
    root.title(f"Review Email Application to {to_email}")
    root.geometry("900x750")
    root.attributes('-topmost', True)

    tk.Label(root, text="To:", font=("Arial", 10, "bold")).pack(anchor="w", padx=10, pady=(10, 0))
    tk.Label(root, text=to_email).pack(anchor="w", padx=10)

    tk.Label(root, text="Attachment:", font=("Arial", 10, "bold")).pack(anchor="w", padx=10, pady=(5, 0))
    tk.Label(root, text=resume_path).pack(anchor="w", padx=10)

    def on_preview():
        if os.path.exists(resume_path):
            os.startfile(resume_path)
            
    def on_edit_source():
        source_path = None
        if resume_format == "rendercv":
            source_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "resume", "rendercv_output", "tailored_resume.yaml"))
        elif resume_format == "latex":
            source_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "resume", "latex_output", "tailored_resume.tex"))
        elif resume_format == "markdown":
            source_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "resume", "tailored_resume.md"))
            
        if source_path and os.path.exists(source_path):
            os.startfile(source_path)
        else:
            messagebox.showwarning("Not Found", "Source file not found or strategy is static.")
            
    def on_recompile():
        try:
            # Enforce UTF-8 encoding so rich (used by rendercv) doesn't crash on Windows with charmap errors
            env = os.environ.copy()
            env["PYTHONIOENCODING"] = "utf-8"
            env["PYTHONUTF8"] = "1"
            
            if resume_format == "rendercv":
                output_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "resume", "rendercv_output"))
                subprocess.run(["uv", "run", "rendercv", "render", "tailored_resume.yaml","--dont-generate-png ","--dont-generate-html"], cwd=output_dir, env=env, check=True)
                messagebox.showinfo("Success", "Resume recompiled successfully!\nYou can preview it again.")
            elif resume_format == "latex":
                output_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "resume", "latex_output"))
                docker_vol = output_dir.replace("\\", "/")
                cmd = ["docker", "run", "--rm", "-v", f"{docker_vol}:/workdir", "moss/xelatex", "xelatex", "-interaction=nonstopmode", "tailored_resume.tex"]
                subprocess.run(cmd, cwd=output_dir, env=env, check=True)
                messagebox.showinfo("Success", "Resume recompiled successfully!\nYou can preview it again.")
            else:
                messagebox.showwarning("Not Supported", f"Recompilation not supported for format: {resume_format}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to recompile:\n{str(e)}")

    btn_resume_frame = tk.Frame(root)
    btn_resume_frame.pack(anchor="w", padx=10, pady=5)
    tk.Button(btn_resume_frame, text="📄 Preview PDF", command=on_preview).pack(side=tk.LEFT, padx=5)
    
    if resume_format:
        tk.Button(btn_resume_frame, text="✏️ Edit Source", command=on_edit_source).pack(side=tk.LEFT, padx=5)
        tk.Button(btn_resume_frame, text="🔄 Re-compile PDF", command=on_recompile).pack(side=tk.LEFT, padx=5)

    tk.Label(root, text="Subject:", font=("Arial", 10, "bold")).pack(anchor="w", padx=10, pady=(10, 0))
    subj_entry = tk.Entry(root, width=100)
    subj_entry.insert(0, subject)
    subj_entry.pack(anchor="w", padx=10)

    tk.Label(root, text="Body:", font=("Arial", 10, "bold")).pack(anchor="w", padx=10, pady=(10, 0))
    body_text = scrolledtext.ScrolledText(root, wrap=tk.WORD, width=95, height=15)
    body_text.insert(tk.END, body)
    body_text.pack(anchor="w", padx=10, pady=(0, 10))

    def on_send():
        result['action'] = 'send'
        result['subject'] = subj_entry.get()
        result['body'] = body_text.get(1.0, tk.END).strip()
        root.destroy()

    def on_skip():
        result['action'] = 'skip'
        root.destroy()

    def on_draft():
        result['action'] = 'draft'
        result['subject'] = subj_entry.get()
        result['body'] = body_text.get(1.0, tk.END).strip()
        root.destroy()

    btn_frame = tk.Frame(root)
    btn_frame.pack(pady=20)

    tk.Button(btn_frame, text="Send Email", bg="green", fg="white", font=("Arial", 14, "bold"), command=on_send, width=15).pack(side=tk.LEFT, padx=10)
    tk.Button(btn_frame, text="Save as Draft", bg="blue", fg="white", font=("Arial", 14, "bold"), command=on_draft, width=15).pack(side=tk.LEFT, padx=10)
    tk.Button(btn_frame, text="Delete / Skip", bg="red", fg="white", font=("Arial", 14, "bold"), command=on_skip, width=15).pack(side=tk.LEFT, padx=10)

    root.mainloop()
    return result


async def main():
    print_lg("Starting Universal Job Application Orchestrator...")
    
    try:
        user_xp = int(years_of_experience)
    except Exception:
        user_xp = 0
    print_lg(f"User Experience Configured: {user_xp} years")
    
    ai_client = None
    if use_AI:
        ai_client = ai_create_openai_client()
    else:
        print_lg("AI is disabled in config/secrets.py. Using static cover letter.")

    plugins = [
        # TechnoparkPlugin(driver, wait, base_url="https://technopark.org"),
        InfoparkPlugin(driver, wait, base_url="https://infopark.in")
    ]

    expanded_search_terms = []
    valid_search_terms = [t for t in search_terms if (isinstance(t, str) and t.strip()) or (isinstance(t, dict) and t.get("keywords", "").strip())]
    
    if use_AI and ai_client and valid_search_terms:
        print_lg("Expanding search keywords using AI to catch synonym job titles...")
        from modules.ai.openaiConnections import ai_answer_question
        prompt = f"I am looking for jobs using these keywords: {valid_search_terms}. Generate 5 highly relevant alternative job titles or keywords that companies might use for the exact same roles. Output ONLY a comma-separated list of 5 terms. No markdown, no explanations."
        try:
            expanded_resp = ai_answer_question(ai_client, prompt, user_information_all="N/A", stream=False)
            if expanded_resp:
                new_terms = [t.strip().strip('\'"').replace('-', ' ') for t in expanded_resp.replace('\n', ',').split(",") if t.strip()]
                expanded_search_terms.extend(new_terms)
                print_lg(f"AI suggested new search terms: {new_terms}")
        except Exception as e:
            print_lg(f"Failed to expand search terms: {e}")

    final_search_terms = list(search_terms) + expanded_search_terms

    for term_dict in final_search_terms:
        keyword = term_dict if isinstance(term_dict, str) else term_dict.get("keywords", "")
        print_lg(f"\n=== Searching for: {keyword} ===")

        for plugin in plugins:
            print_lg(f"\n--- Querying {plugin.name} ---")
            
            jobs = []
            try:
                async for job in plugin.search({"keywords": keyword}):
                    jobs.append(job)
            except Exception as e:
                print_lg(f"Error searching on {plugin.name}: {e}")
                continue
            
            print_lg(f"Found {len(jobs)} jobs on {plugin.name}.")

            for job in jobs:
                print_lg(f"\nProcessing Job: {job.title} at {job.company}")
                try:
                    job = await plugin.fetch_details(job)
                except Exception as e:
                    print_lg(f"Failed to fetch details for {job.title}: {e}")
                    continue

                job_text = (job.title or "") + " " + (job.description or "")
                min_xp = extract_min_experience(job_text)
                if min_xp > user_xp:
                    print_lg(f"Skipping job: Requires {min_xp} years of experience, but you have {user_xp}.")
                    continue
                
                if use_AI and ai_client:
                    from modules.ai.openaiConnections import ai_check_job_relevance
                    print_lg("Evaluating semantic job relevance...")
                    relevance = ai_check_job_relevance(ai_client, job.title, job.description, job.company, user_information_all)
                    if not relevance.get("relevant", True):
                        print_lg(f"Skipping job (AI Filter): {relevance.get('reason')}")
                        continue

                if job.apply_type == ApplyType.EMAIL and job.hr_email:
                    print_lg(f"HR Email found: {job.hr_email}")
                    
                    subject = f"Application for {job.title} - {first_name} {last_name}"
                    body = static_cover_letter
                    current_resume_path = default_resume_path
                    
                    if use_AI and ai_client:
                        print_lg("Generating AI cover letter automatically...")
                        prompt = f"""
                                You are an expert resume writer and recruiter.

                                Your task is to write a highly personalized email cover letter.

                                Job Title:
                                {job.title}

                                Company:
                                {job.company}

                                Job Description:
                                {job.description}

                                Instructions:
                                1. Match the candidate's experience to the job requirements.
                                2. Emphasize the most relevant projects, skills, and achievements.
                                3. Do not fabricate any experience or skills.
                                4. Keep the email between 180 and 250 words.
                                5. Use a professional yet conversational tone.
                                6. Avoid clichés and overly formal language.
                                7. Make the email sound like it was written by a real person.
                                8. Begin with a greeting and end with a professional sign-off.
                                9. Output only the email body with no markdown, explanations, or additional text.
                                """
                        try:
                            ai_body = ai_answer_question(
                                ai_client, 
                                prompt, 
                                question_type="textarea", 
                                user_information_all=f"Name: {first_name} {last_name}, Location: {current_city}, Experience: {user_xp} years."
                            )
                            if ai_body and isinstance(ai_body, str):
                                body = ai_body
                        except Exception as e:
                            print_lg(f"Failed to generate AI cover letter, using static fallback. Error: {e}")

                    # Route Resume Generation Strategy
                    if resume_strategy == "static_folder":
                        # Look for resume in `all resumes/<keyword>/`
                        folder_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "all resumes", keyword.strip()))
                        static_resume_found = False
                        
                        if os.path.exists(folder_path):
                            for file in os.listdir(folder_path):
                                if file.lower().endswith(('.pdf', '.md', '.tex')):
                                    current_resume_path = os.path.join(folder_path, file)
                                    print_lg(f"Fetched static resume from: {current_resume_path}")
                                    static_resume_found = True
                                    break
                                    
                        if not static_resume_found:
                            print_lg(f"WARNING: No static resume found in '{folder_path}'. Using default resume.")
                            
                    elif resume_strategy == "dynamic_ai" and use_AI and ai_client:
                        # Generate tailored AI Resume
                        try:
                            print_lg(f"Generating AI tailored resume in '{resume_format}' format...")
                            
                            # LaTeX needs a template path, RenderCV/Markdown don't.
                            template_path = None
                            if resume_format == "latex":
                                template_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "latex-template", "resume-template", "main.tex"))
                                
                            ai_resume_path = ai_generate_resume(
                                client=ai_client,
                                job_description=job.description or "",
                                about_company=job.company or "",
                                required_skills={},
                                user_information_all=user_information_all,
                                resume_format=resume_format,
                                latex_template_path=template_path
                            )
                            if ai_resume_path and os.path.exists(ai_resume_path):
                                current_resume_path = ai_resume_path
                            
                            # Check if the user selected markdown, and try to convert to PDF or warn them.
                            if resume_format == "markdown" and current_resume_path.endswith('.md'):
                                print_lg("NOTE: Resume was generated as Markdown (.md). To generate a PDF, please set resume_format = 'rendercv' or 'latex' in config/settings.py.")
                        except Exception as e:
                            print_lg(f"Failed to generate AI resume, using default resume. Error: {e}")

                    body = body.replace("[Job Title]", job.title).replace("[Company Name]", job.company)
                    body = body.replace("{{JOB_TITLE}}", job.title).replace("{{COMPANY_NAME}}", job.company)
                    
                    print_lg("Awaiting user review in UI popup...")
                    current_resume_format = resume_format if resume_strategy == "dynamic_ai" else None
                    review = review_and_edit_email(job.hr_email, subject, body, current_resume_path, current_resume_format)
                    
                    if review['action'] == 'send':
                        success = send_job_application_email("lokia847@gmail.com", review['subject'], review['body'], current_resume_path)
                        if success:
                            print_lg("Application submitted successfully!")
                    elif review['action'] == 'draft':
                        draft_dir = os.path.join(os.path.dirname(__file__), "drafts")
                        os.makedirs(draft_dir, exist_ok=True)
                        draft_file = os.path.join(draft_dir, f"{job.company}_{job.title}_draft.txt".replace(" ", "_").replace("/", "_"))
                        with open(draft_file, "w", encoding="utf-8") as f:
                            f.write(f"To: {"lokia847@gmail.com"}\nSubject: {review['subject']}\nAttachment: {current_resume_path}\n\n{review['body']}")
                        print_lg(f"Email saved as draft to {draft_file}")
                    else:
                        print_lg("Skipped / Deleted application.")
                        
                elif job.apply_type == ApplyType.EXTERNAL_LINK and job.apply_url:
                    print_lg(f"External apply link found: {job.apply_url}")
                    
                    # Ensure resume is generated if strategy is dynamic_ai
                    current_resume_path = default_resume_path
                    if resume_strategy == "dynamic_ai" and use_AI and ai_client:
                        try:
                            template_path = None
                            if resume_format == "latex":
                                template_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "latex-template", "resume-template", "main.tex"))
                            ai_resume_path = ai_generate_resume(
                                client=ai_client,
                                job_description=job.description or "",
                                about_company=job.company or "",
                                required_skills={},
                                user_information_all=user_information_all,
                                resume_format=resume_format,
                                latex_template_path=template_path
                            )
                            if ai_resume_path and os.path.exists(ai_resume_path):
                                current_resume_path = ai_resume_path
                        except Exception as e:
                            print_lg(f"Failed to generate AI resume for external form, using default. Error: {e}")

                    from config.personals import ats_password, email
                    from config.settings import agent_max_steps
                    
                    # Construct full applicant_data mimicking htmlscratch.py
                    applicant_data = {
                        "firstName": first_name,
                        "middleName": middle_name,
                        "lastName": last_name,
                        "fullName": f"{first_name} {middle_name} {last_name}".replace("  ", " ").strip(),
                        "email": email,
                        "password": ats_password,
                        "phone": phone_number,
                        "city": current_city,
                        "street": street,
                        "state": state,
                        "zipcode": zipcode,
                        "country": country,
                        "resumePath": os.path.abspath(current_resume_path),
                        "yearsOfExperience": years_of_experience,
                        "requireVisa": require_visa,
                        "website": website,
                        "linkedIn": linkedIn,
                        "citizenship": us_citizenship,
                        "desiredSalary": str(desired_salary),
                        "currentCTC": str(current_ctc),
                        "noticePeriod": str(notice_period),
                        "headline": linkedin_headline,
                        "summary": linkedin_summary,
                        "coverLetter": cover_letter,
                        "recentEmployer": recent_employer,
                        "confidenceLevel": confidence_level,
                        "gender": gender,
                        "ethnicity": ethnicity,
                        "disabilityStatus": disability_status,
                        "veteranStatus": veteran_status,
                        "userProfile": user_information_all,
                    }
                    
                    print_lg(f"Starting Universal Browser Agent for {job.apply_url}...")
                    try:
                        from modules.browser_agent.agent_loop import run_agent
                        run_agent(driver, job.apply_url, applicant_data, ai_client, max_steps=agent_max_steps)
                        print_lg("External form application completed.")
                    except Exception as e:
                        print_lg(f"External form application failed or skipped: {e}")
                else:
                    print_lg(f"Job does not support email/external application or none found.")

    if ai_client:
        ai_close_openai_client(ai_client)
    
    print_lg("\nOrchestrator run completed.")
    driver.quit()

if __name__ == "__main__":
    asyncio.run(main())

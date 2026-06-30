import os
import sys
import asyncio
import re
import tkinter as tk
from tkinter import scrolledtext

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from modules.open_chrome import driver, wait
from plugins.base import ApplyType
from plugins.technopark.plugin import TechnoparkPlugin
from plugins.infopark.plugin import InfoparkPlugin
from modules.email_sender import send_job_application_email
from modules.helpers import print_lg
from config.search import search_terms
from config.questions import cover_letter as static_cover_letter, default_resume_path, years_of_experience, user_information_all
from config.personals import *
from config.secrets import use_AI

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

def review_and_edit_email(to_email: str, subject: str, body: str, resume_path: str) -> dict:
    """
    Pops up a Tkinter UI for the user to review and edit the generated email and resume before sending.
    Returns a dictionary with 'action' (send/skip/draft), 'subject', and 'body'.
    """
    result = {'action': 'skip', 'subject': subject, 'body': body}

    root = tk.Tk()
    root.title(f"Review Email Application to {to_email}")
    root.geometry("800x700")
    root.attributes('-topmost', True)

    tk.Label(root, text="To:", font=("Arial", 10, "bold")).pack(anchor="w", padx=10, pady=(10, 0))
    tk.Label(root, text=to_email).pack(anchor="w", padx=10)

    tk.Label(root, text="Attachment:", font=("Arial", 10, "bold")).pack(anchor="w", padx=10, pady=(5, 0))
    tk.Label(root, text=resume_path).pack(anchor="w", padx=10)

    tk.Label(root, text="Subject:", font=("Arial", 10, "bold")).pack(anchor="w", padx=10, pady=(10, 0))
    subj_entry = tk.Entry(root, width=100)
    subj_entry.insert(0, subject)
    subj_entry.pack(anchor="w", padx=10)

    tk.Label(root, text="Body:", font=("Arial", 10, "bold")).pack(anchor="w", padx=10, pady=(10, 0))
    body_text = scrolledtext.ScrolledText(root, wrap=tk.WORD, width=95, height=20)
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
        TechnoparkPlugin(driver, wait, base_url="https://technopark.org"),
        # InfoparkPlugin(driver, wait, base_url="https://infopark.in")
    ]

    for term_dict in search_terms:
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
                
                if job.apply_type == ApplyType.EMAIL and job.hr_email:
                    print_lg(f"HR Email found: {job.hr_email}")
                    
                    subject = f"Application for {job.title} - {first_name} {last_name}"
                    body = static_cover_letter
                    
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

                    # Replace static placeholders if any
                    body = body.replace("[Job Title]", job.title).replace("[Company Name]", job.company)
                    body = body.replace("{{JOB_TITLE}}", job.title).replace("{{COMPANY_NAME}}", job.company)
                    
                    current_resume_path = default_resume_path
                    if use_AI and ai_client:
                        print_lg("Generating tailored AI resume...")
                        gen_resume = ai_generate_resume(
                            client=ai_client,
                            job_description=job.description or "",
                            about_company=job.company or "",
                            required_skills={},
                            user_information_all=user_information_all
                        )
                        if gen_resume:
                            current_resume_path = gen_resume
                    
                    print_lg("Awaiting user review in UI popup...")
                    review = review_and_edit_email("lokia847@gmail.com", subject, body, current_resume_path)
                    
                    if review['action'] == 'send':
                        success = send_job_application_email("lokia847@gmail.com", review['subject'], review['body'], current_resume_path)
                        if success:
                            print_lg("Application submitted successfully!")
                    elif review['action'] == 'draft':
                        draft_dir = os.path.join(os.path.dirname(__file__), "drafts")
                        os.makedirs(draft_dir, exist_ok=True)
                        draft_file = os.path.join(draft_dir, f"{job.company}_{job.title}_draft.txt".replace(" ", "_").replace("/", "_"))
                        with open(draft_file, "w", encoding="utf-8") as f:
                            f.write(f"To: {"lokia847@gmail.com"}\nSubject: {review['subject']}\nAttachment: {default_resume_path}\n\n{review['body']}")
                        print_lg(f"Email saved as draft to {draft_file}")
                    else:
                        print_lg("Skipped / Deleted application.")
                else:
                    print_lg(f"Job does not support email application or no HR email found.")

    if ai_client:
        ai_close_openai_client(ai_client)
    
    print_lg("\nOrchestrator run completed.")
    driver.quit()

if __name__ == "__main__":
    asyncio.run(main())

import os
import re
import subprocess
from modules.helpers import print_lg
from modules.ai.openaiConnections import ai_completion

def generate_latex_resume_docker(client, job_description: str, about_company: str, user_information_all: str, template_path: str) -> str | None:
    """
    Reads a local LaTeX template, asks the AI to tailor its content based on the job description, 
    saves the tailored .tex file, and compiles it to PDF using the moss/xelatex Docker image.
    """
    print_lg("Generating tailored LaTeX resume...")
    
    if not os.path.exists(template_path):
        print_lg(f"Template not found at {template_path}")
        return None
        
    with open(template_path, 'r', encoding='utf-8') as f:
        latex_template = f.read()

    prompt = f"""You are an expert resume writer. I am giving you a LaTeX resume template.
Your task is to populate this exact LaTeX template with my information, tailored for the following job.

Job Description:
{job_description}

Company:
{about_company}

User Information (Master Data):
{user_information_all}

Instructions:
1. DO NOT change the preamble, formatting commands, or structure of the LaTeX document.
2. ONLY replace the text content (experience, projects, skills, summary) with tailored information from the User Information.
3. Ensure you escape LaTeX special characters (like %, &, $, #, _) properly in the content you add.
4. Output ONLY the raw LaTeX code block. Do not include markdown formatting like ```latex.

Template:
{latex_template}
"""
    
    try:
        messages = [{"role": "user", "content": prompt}]
        response = ai_completion(client, messages, stream=False)
        
        if not response: return None
        
        # Strip potential markdown code block markers robustly
        match = re.search(r'```(?:latex|tex)?\n(.*?)\n```', response, re.DOTALL | re.IGNORECASE)
        if match:
            response = match.group(1)
        else:
            response = response.replace('```latex', '').replace('```tex', '').replace('```', '').strip()
                
        # Save tailored .tex
        output_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "resume", "latex_output"))
        os.makedirs(output_dir, exist_ok=True)
        tex_file = os.path.join(output_dir, "tailored_resume.tex")
        pdf_file = os.path.join(output_dir, "tailored_resume.pdf")
        
        with open(tex_file, "w", encoding="utf-8") as f:
            f.write(response)
            
        print_lg(f"Saved tailored .tex to {tex_file}.")
        
        # Check if Docker is running
        try:
            subprocess.run(["docker", "info"], check=True, capture_output=True)
        except (subprocess.CalledProcessError, FileNotFoundError):
            print_lg("Docker is not running or not installed. Please start Docker Desktop to compile the PDF.")
            return None
            
        # Check if moss/xelatex image exists, if not pull it
        print_lg("Checking for moss/xelatex Docker image...")
        img_check = subprocess.run(["docker", "images", "-q", "moss/xelatex"], capture_output=True, text=True)
        if not img_check.stdout.strip():
            print_lg("Docker image 'moss/xelatex' not found locally. Pulling image (this may take a few minutes)...")
            subprocess.run(["docker", "pull", "moss/xelatex"], check=True)
            
        print_lg("Compiling LaTeX to PDF via Docker. Please wait, this takes a few moments...")
        
        # Compile via Docker
        docker_vol = output_dir.replace("\\", "/")
        cmd = ["docker", "run", "--rm", "-v", f"{docker_vol}:/workdir", "moss/xelatex", "xelatex", "-interaction=nonstopmode", "tailored_resume.tex"]
        
        subprocess.run(cmd, cwd=output_dir, check=True, capture_output=True)
        subprocess.run(cmd, cwd=output_dir, check=True, capture_output=True) # Second pass for references
        
        if os.path.exists(pdf_file):
            print_lg(f"Successfully compiled PDF: {pdf_file}")
            return pdf_file
        else:
            print_lg("PDF compilation failed silently.")
            return None
            
    except subprocess.CalledProcessError as e:
        err_out = e.stdout.decode('utf-8', errors='ignore') if getattr(e, 'stdout', None) else ""
        err_err = e.stderr.decode('utf-8', errors='ignore') if getattr(e, 'stderr', None) else ""
        err_msg = err_err.strip() if err_err.strip() else err_out.strip()
        if not err_msg: err_msg = str(e)
        print_lg(f"Docker compilation failed. Error output:\n{err_msg[:1500]}")
        return None
    except Exception as e:
        print_lg(f"Error in LaTeX generation: {e}")
        return None


def generate_rendercv_resume(client, job_description: str, about_company: str, user_information_all: str) -> str | None:
    """
    Generates a RenderCV compliant YAML file tailored for the job, 
    and calls `rendercv render` to produce the PDF.
    """
    print_lg("Generating tailored RenderCV YAML resume...")
    
    prompt_file = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "prompt", "rendercv_system.txt"))
    if os.path.exists(prompt_file):
        with open(prompt_file, 'r', encoding='utf-8') as f:
            system_prompt = f.read()
    else:
        system_prompt = "You are an expert resume writer. Generate a valid RenderCV YAML file."

    prompt = f"""{system_prompt}

---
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
        
        if not response: return None
        
        # Strip potential markdown code block markers robustly
        match = re.search(r'```(?:yaml)?\n(.*?)\n```', response, re.DOTALL | re.IGNORECASE)
        if match:
            response = match.group(1)
        else:
            response = response.replace('```yaml', '').replace('```', '').strip()
                
        output_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "resume", "rendercv_output"))
        os.makedirs(output_dir, exist_ok=True)
        
        # Clean previous PDF artifacts to prevent os.walk from grabbing an old file
        for root, dirs, files in os.walk(output_dir):
            for file in files:
                if file.endswith(".pdf"):
                    try:
                        os.remove(os.path.join(root, file))
                    except Exception:
                        pass
                        
        yaml_file = os.path.join(output_dir, "tailored_resume.yaml")
        
        with open(yaml_file, "w", encoding="utf-8") as f:
            f.write(response)
            
        print_lg(f"Saved RenderCV YAML to {yaml_file}. Rendering...")
        
        # Call rendercv
        cmd = ["uv", "run", "rendercv", "render", "tailored_resume.yaml"]
        subprocess.run(cmd, cwd=output_dir, check=True, capture_output=True)
        
        # Find the generated PDF
        for root, dirs, files in os.walk(output_dir):
            for file in files:
                if file.endswith(".pdf"):
                    pdf_path = os.path.join(root, file)
                    print_lg(f"Successfully rendered RenderCV PDF: {pdf_path}")
                    return pdf_path
                    
        return None
        
    except subprocess.CalledProcessError as e:
        print_lg(f"RenderCV rendering failed. Make sure rendercv is installed. Error: {e.stderr.decode('utf-8', errors='ignore')}")
        return None
    except Exception as e:
        print_lg(f"Error in RenderCV generation: {e}")
        return None

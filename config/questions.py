


###################################################### APPLICATION INPUTS ######################################################


# >>>>>>>>>>> Easy Apply Questions & Inputs <<<<<<<<<<<

# Give an relative path of your default resume to be uploaded. If file in not found, will continue using your previously uploaded resume in LinkedIn.
default_resume_path = "resume/Hareesh_T_SoftwareOne_SOC_Analyst.pdf"      # (In Development)

# What do you want to answer for questions that ask about years of experience you have, this is different from current_experience? 
years_of_experience = "3"          # A number in quotes Eg: "0","1","2","3","4", etc.

# Do you need visa sponsorship now or in future?
require_visa = "No"               # "Yes" or "No"

# What is the link to your portfolio website, leave it empty as "", if you want to leave this question unanswered
website = "https://github.com/Hari-Oggy"                        # "www.example.bio" or "" and so on....

# Please provide the link to your LinkedIn profile.
linkedIn = "https://www.linkedin.com/in/hareesh-t-081aa8244"       # "https://www.linkedin.com/in/example" or "" and so on...

# What is the status of your citizenship? # If left empty as "", tool will not answer the question. However, note that some companies make it compulsory to be answered
# Valid o:ptions are: "U.S. Citizen/Permanent Resident", "Non-citizen allowed to work for any employer", "Non-citizen allowed to work for current employer", "Non-citizen seeking work authorization", "Canadian Citizen/Permanent Resident" or "Other"
us_citizenship = "Other"



## SOME ANNOYING QUESTIONS BY COMPANIES 🫠 ##

# What to enter in your desired salary question (American and European), What is your expected CTC (South Asian and others)?, only enter in numbers as some companies only allow numbers,
desired_salary = 900000          # 80000, 90000, 100000 or 120000 and so on... Do NOT use quotes
'''
Note: If question has the word "lakhs" in it (Example: What is your expected CTC in lakhs), 
then it will add '.' before last 5 digits and answer. Examples: 
* 2400000 will be answered as "24.00"
* 850000 will be answered as "8.50"
And if asked in months, then it will divide by 12 and answer. Examples:
* 2400000 will be answered as "200000"
* 850000 will be answered as "70833"
'''

# What is your current CTC? Some companies make it compulsory to be answered in numbers...
current_ctc = 600000            # 800000, 900000, 1000000 or 1200000 and so on... Do NOT use quotes
'''
Note: If question has the word "lakhs" in it (Example: What is your current CTC in lakhs), 
then it will add '.' before last 5 digits and answer. Examples: 
* 2400000 will be answered as "24.00"
* 850000 will be answered as "8.50"
# And if asked in months, then it will divide by 12 and answer. Examples:
# * 2400000 will be answered as "200000"
# * 850000 will be answered as "70833"
'''

# (In Development) # Currency of salaries you mentioned. Companies that allow string inputs will add this tag to the end of numbers. Eg: 
# currency = "INR"                 # "USD", "INR", "EUR", etc.

# What is your notice period in days?
notice_period = 10                   # Any number >= 0 without quotes. Eg: 0, 7, 15, 30, 45, etc.
'''
Note: If question has 'month' or 'week' in it (Example: What is your notice period in months), 
then it will divide by 30 or 7 and answer respectively. Examples:
* For notice_period = 66:
  - "66" OR "2" if asked in months OR "9" if asked in weeks
* For notice_period = 15:"
  - "15" OR "0" if asked in months OR "2" if asked in weeks
* For notice_period = 0:
  - "0" OR "0" if asked in months OR "0" if asked in weeks
'''

# Your LinkedIn headline in quotes Eg: "Software Engineer @ Google, Masters in Computer Science", "Recent Grad Student @ MIT, Computer Science"
linkedin_headline = "L1 SOC Analyst| Application Security | MCA Candidate 2026" # "Headline" or "" to leave this question unanswered

# Your summary in quotes, use \n to add line breaks if using single quotes "Summary".You can skip \n if using triple quotes """Summary"""
linkedin_summary = """
Security-focused MCA candidate (CGPA 8.96, graduating 2026) seeking an L1 SOC Analyst role. Hands-on experience with real-time alert triage, SIEM log analysis, endpoint security monitoring, and security event investigation. Built a multi-agent CVE threat detection pipeline.
"""

'''
Note: If left empty as "", the tool will not answer the question. However, note that some companies make it compulsory to be answered. Use \n to add line breaks.
''' 

# Your cover letter in quotes, use \n to add line breaks if using single quotes "Cover Letter".You can skip \n if using triple quotes """Cover Letter""" (This question makes sense though)
cover_letter = """
Dear Hiring Team,

I am writing to express my interest in the {{JOB_TITLE}} opportunity at {{COMPANY_NAME}}. I am currently pursuing a Master of Computer Applications (MCA) with a specialization in Artificial Intelligence and Machine Learning at Amrita Vishwa Vidyapeetham.

Through academic projects, personal initiatives, and open-source contributions, I have gained hands-on experience in software development, backend engineering, AI-powered applications, cloud technologies, and automation. I have built projects involving REST APIs, databases, containerized applications, CI/CD workflows, and modern development tools, which have strengthened my problem-solving abilities and understanding of software engineering best practices.

I enjoy learning new technologies and adapting to different technical environments. Beyond personal projects, I actively contribute to open-source software, where I have successfully contributed code to Rust-based projects. Working with real-world codebases has improved my collaboration, debugging, testing, and version control skills while reinforcing the importance of writing clean, maintainable code.

I am seeking an opportunity where I can contribute, learn from experienced engineers, and continue growing as a developer. I am confident that my enthusiasm for continuous learning, strong technical foundation, and commitment to delivering quality software would allow me to make a positive contribution to your team.

Thank you for considering my application. I would welcome the opportunity to discuss how my skills and passion for technology can contribute to your organization.

Sincerely,

Hareesh T

Email: hareesh9320@gmail.com

GitHub: https://github.com/Hari-Oggy

website: https://hareeshdev.vercel.app/

LinkedIn: https://linkedin.com/in/hareesh-t-081aa8244
"""


# Your user_information_all letter in quotes, use \n to add line breaks if using single quotes "user_information_all".You can skip \n if using triple quotes """user_information_all""" (This question makes sense though)
# We use this to pass to AI to generate answer from information , Assuing Information contians eg: resume  all the information like name, experience, skills, Country, any illness etc. 
# user_information_all ="""
# Name: Hareesh T
# Role: Software Engineer / SDE / Full-Stack Developer / Backend Engineer / Web Developer / AI Engineer / Machine Learning Engineer / GenAI Developer / LLM Engineer / Agentic AI Developer / SOC Analyst / Security Engineer / GRC Analyst / Information Security Specialist
# Phone: +91 8848744571
# Email: hareesh9320@gmail.com
# Location: India
# GitHub: https://github.com/Hari-Oggy
# LinkedIn: https://www.linkedin.com/in/hareesh-t-081aa8244

# Summary: Versatile MCA candidate (CGPA 8.96, graduating 2026) seeking roles in Software Engineering, AI Development, or Cybersecurity. Hands-on experience across the full stack (MERN/MEAN), agentic AI development, and security operations (SOC, GRC). Passionate about building intelligent, secure, and scalable systems using modern backend languages and AI architectures.

# Core Competencies:
# - Software Engineering & Full-Stack: MERN & MEAN Stacks, Full-Stack Web Development, Microservices, REST APIs
# - Programming Languages: Java, Rust, Go, Python, JavaScript, TypeScript, Bash
# - AI & Machine Learning: Agentic AI, AI Engineering, LLMs, AI-powered applications
# - Cybersecurity (SOC & GRC): Security Operations, Governance Risk & Compliance (GRC), SIEM (Microsoft Sentinel), Endpoint Security, Incident Management
# - Threat Detection & Vuln Mgmt: MITRE ATT&CK, Wireshark, Nmap, CVE analysis, VAPT, OWASP Top 10, Nuclei, Burp Suite

# Projects:
# - DevAssist AI — Automated Security Monitoring & Incident Logging Agent (Python/AI)
# - FileShareSecure — Encrypted P2P File Transfer with Threat Hardening
# - PII Redactor — LLM Reverse Proxy with Auth & Access Controls
# - Full-Stack & AI Web Development — Built applications using React, Node.js, and AI integrations with secure backends.

# Certifications: Cisco Ethical Hacker

# Education:
# - MCA, Amrita Vishwa Vidyapeetham, Kollam (2024-2026)
# - BCA, Kerala University (2020-2023)
# """

user_information_all = """
Name: Hareesh T

Role:
Red Team Operator / Offensive Security Engineer / Penetration Tester / Ethical Hacker / Security Researcher / Adversary Emulation Engineer / Vulnerability Assessment & Penetration Tester (VAPT) / Application Security Engineer / Detection Engineer / SOC Analyst

Phone: +91 8848744571
Email: hareesh9320@gmail.com
Location: India

GitHub: https://github.com/Hari-Oggy
LinkedIn: https://www.linkedin.com/in/hareesh-t-081aa8244

Summary:
MCA candidate (CGPA 8.96, graduating 2026) with a strong foundation in offensive cybersecurity, application security, and secure software development. Experienced in vulnerability assessment, penetration testing, threat detection, and security operations. Passionate about adversary emulation, exploit research, red team operations, and identifying security weaknesses across web applications, networks, APIs, and cloud environments. Combines software engineering skills with offensive security techniques to automate security testing and improve defensive capabilities.

Core Competencies:

Offensive Security:
- Red Team Operations
- Adversary Emulation
- Vulnerability Assessment & Penetration Testing (VAPT)
- Web Application Penetration Testing
- API Security Testing
- Network Penetration Testing
- Active Directory Fundamentals
- Privilege Escalation
- Enumeration & Reconnaissance
- Post-Exploitation Concepts
- Exploit Validation

Security Frameworks:
- MITRE ATT&CK
- OWASP Top 10
- OWASP API Security Top 10
- NIST Cybersecurity Framework
- Cyber Kill Chain
- CVSS
- CVE Analysis

Security Tools:
- Burp Suite
- Nmap
- Wireshark
- Nuclei
- Metasploit Framework
- SQLMap
- Gobuster
- FFUF
- Nikto
- John the Ripper
- Hashcat
- Microsoft Sentinel
- Linux Security Tools

Programming & Scripting:
- Python
- Bash
- Go
- Rust
- Java
- JavaScript
- TypeScript

Development Skills:
- Secure Coding
- REST APIs
- Backend Development
- Full Stack Development
- Authentication & Authorization
- Secure System Design

Cloud & Operating Systems:
- Linux
- Windows
- Git
- Docker
- Networking Fundamentals
- TCP/IP
- DNS
- HTTP/HTTPS

Projects:

DevAssist AI
- AI-powered Security Monitoring and Incident Response Assistant
- Automated log analysis
- Threat detection workflows
- Incident summarization
- Security event correlation

FileShareSecure
- Secure encrypted peer-to-peer file sharing platform
- End-to-end encryption
- Secure authentication
- Access control
- Threat-resistant architecture

PII Redactor
- Secure LLM reverse proxy
- Authentication and authorization
- Prompt security
- Sensitive data masking
- API security controls

Security Research & Labs
- Web application vulnerability assessments
- OWASP Top 10 testing
- API security testing
- CVE analysis
- Network reconnaissance
- Service enumeration
- Vulnerability validation using Nuclei, Burp Suite, and Nmap

Certifications:
- Cisco Ethical Hacker

Education:
- MCA, Amrita Vishwa Vidyapeetham, Kollam (2024–2026)
- BCA, Kerala University (2020–2023)
"""

##<
'''
Note: If left empty as "", the tool will not answer the question. However, note that some companies make it compulsory to be answered. Use \n to add line breaks.
''' 

# Name of your most recent employer
recent_employer = "Not Applicable" # "", "Lala Company", "Google", "Snowflake", "Databricks"

# Example question: "On a scale of 1-10 how much experience do you have building web or mobile applications? 1 being very little or only in school, 10 being that you have built and launched applications to real users"
confidence_level = "8"             # Any number between "1" to "10" including 1 and 10, put it in quotes ""
##



# >>>>>>>>>>> RELATED SETTINGS <<<<<<<<<<<

## Allow Manual Inputs
# Should the tool pause before every submit application during easy apply to let you check the information?
pause_before_submit = True         # True or False, Note: True or False are case-sensitive
'''
Note: Will be treated as False if `run_in_background = True`
'''

# Should the tool pause if it needs help in answering questions during easy apply?
# Note: If set as False will answer randomly...
pause_at_failed_question = True    # True or False, Note: True or False are case-sensitive
'''
Note: Will be treated as False if `run_in_background = True`
'''
##

# Do you want to overwrite previous answers?
overwrite_previous_answers = False # True or False, Note: True or False are case-sensitive







############################################################################################################

############################################################################################################

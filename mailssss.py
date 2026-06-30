import smtplib
from email.message import EmailMessage
import os
from config.secrets import gmail_user, gmail_app_password
from modules.helpers import print_lg

def send_job_application_email(to_email: str, subject: str, body: str, resume_path: str = None) -> bool:
    """
    Sends an email application via Gmail SMTP.
    Returns True if sent successfully, False otherwise.
    """
    if not gmail_user or not gmail_app_password:
        print_lg("ERROR: Gmail credentials not configured in config/secrets.py")
        return False

    msg = EmailMessage()
    msg['Subject'] = subject
    msg['From'] = gmail_user
    msg['To'] = to_email
    msg.set_content(body)

    # Attach resume if provided
    if resume_path and os.path.exists(resume_path):
        with open(resume_path, 'rb') as f:
            pdf_data = f.read()
            pdf_name = os.path.basename(resume_path)
            
        msg.add_attachment(
            pdf_data,
            maintype='application',
            subtype='pdf',
            filename=pdf_name
        )
    else:
        print_lg(f"Warning: Resume not found at {resume_path} or not provided.")

    try:
        print_lg(f"Connecting to Gmail SMTP to send email to {to_email}...")
        with smtplib.SMTP('smtp.gmail.com', 587) as server:
            server.ehlo()
            server.starttls()
            server.login(gmail_user, gmail_app_password)
            server.send_message(msg)
            print_lg(f"Successfully sent application email to {to_email}")
            return True
    except Exception as e:
        print_lg(f"Failed to send email: {e}")
        return False



if __name__=="__main__":
    send_job_application_email("lokia847@gmail.com","hello this is mock email sending","hwllo this moke data by me is this working or ","./resume/Hareesh_UST_2026.pdf")
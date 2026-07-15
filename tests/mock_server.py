import os
import sys
from flask import Flask, jsonify, request

app = Flask(__name__)

# Mock Data for Technopark API
TECHNOPARK_JOBS = [
    {
        "id": "tp1",
        "title": "Technopark Python Developer",
        "company": "TP Company A",
        "location": "Trivandrum",
        "description": "Python, Django, Flask developer"
    },
    {
        "id": "tp2",
        "title": "Technopark Frontend Engineer",
        "company": "TP Company B",
        "location": "Trivandrum",
        "description": "React, TypeScript developer"
    },
    {
        "id": "tp3",
        "title": "Technopark No-Email Job",
        "company": "TP Company C",
        "location": "Trivandrum",
        "description": "A job with no contact email"
    }
]

@app.route('/api/paginated-jobs', methods=['GET'])
def get_paginated_jobs():
    search = request.args.get('search', '').lower()
    page = request.args.get('page', '1')
    
    if search == "empty":
        return jsonify({"jobs": [], "page": int(page), "total_pages": 1})
    
    if search == "malformed":
        # Returns a JSON dictionary, but "jobs" is a string instead of a list
        return jsonify({"jobs": "malformed_not_a_list", "page": int(page)})

    if search == "badjson":
        # Returns syntactically invalid JSON
        return "{\"jobs\": [ {id: 1, title: ", 200, {'Content-Type': 'application/json'}

    # Regular filter
    filtered_jobs = [
        job for job in TECHNOPARK_JOBS 
        if search in job['title'].lower() or search in job['company'].lower()
    ]
    return jsonify({"jobs": filtered_jobs, "page": int(page), "total_pages": 1})

@app.route('/technopark/job/<id>', methods=['GET'])
def get_technopark_job(id):
    if id == "tp1":
        return """
        <html>
            <body>
                <h1>Technopark Python Developer</h1>
                <p>Company: TP Company A</p>
                <p>Send your resume to hr@company.com to apply.</p>
            </body>
        </html>
        """
    elif id == "tp2":
        return """
        <html>
            <body>
                <h1>Technopark Frontend Engineer</h1>
                <p>Company: TP Company B</p>
                <p>Please contact us: <a href="mailto:recruiter@tech.com">recruiter@tech.com</a></p>
            </body>
        </html>
        """
    elif id == "tp3":
        return """
        <html>
            <body>
                <h1>Technopark No-Email Job</h1>
                <p>Company: TP Company C</p>
                <p>No email address on this page. Apply via platform.</p>
            </body>
        </html>
        """
    else:
        return "Job Not Found", 404

@app.route('/infopark/companies-job', methods=['GET'])
def get_infopark_jobs():
    search = request.args.get('search', '').lower()
    if search == "empty":
        return """
        <html>
            <body>
                <h1>Infopark Jobs Search</h1>
                <p>No jobs found.</p>
            </body>
        </html>
        """
    
    if search == "incomplete":
        # Missing "Posted Date" column and title cell has no link
        return """
        <html>
            <body>
                <h1>Infopark Jobs</h1>
                <table class="job-list">
                    <thead>
                        <tr>
                            <th>Job Title</th>
                            <th>Company</th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr>
                            <td>Infopark Python Dev (No Link)</td>
                            <td>IP Company A</td>
                        </tr>
                    </tbody>
                </table>
            </body>
        </html>
        """

    # Normal Response
    return """
    <html>
        <body>
            <h1>Infopark Jobs</h1>
            <table class="job-list">
                <thead>
                    <tr>
                        <th>Job Title</th>
                        <th>Company</th>
                        <th>Posted Date</th>
                    </tr>
                </thead>
                <tbody>
                    <tr>
                        <td><a href="http://127.0.0.1:5001/infopark/job/ip1">Infopark Python Dev</a></td>
                        <td>IP Company A</td>
                        <td>2026-06-30</td>
                    </tr>
                    <tr>
                        <td><a href="http://127.0.0.1:5001/infopark/job/ip2">Infopark QA Engineer</a></td>
                        <td>IP Company B</td>
                        <td>2026-06-30</td>
                    </tr>
                </tbody>
            </table>
        </body>
    </html>
    """

@app.route('/infopark/job/<id>', methods=['GET'])
def get_infopark_job(id):
    if id == "ip1":
        return """
        <html>
            <body>
                <h1>Infopark Python Dev</h1>
                <p>Send CV to jobs@infopark.com</p>
            </body>
        </html>
        """
    elif id == "ip2":
        return """
        <html>
            <body>
                <h1>Infopark QA Engineer</h1>
                <p>Send CV to qa@infopark.com</p>
            </body>
        </html>
        """
    else:
        return "Job Not Found", 404

@app.route('/remote/jobs', methods=['GET'])
def get_remote_jobs():
    search = request.args.get('search', '').lower()
    if search == "empty":
        return """
        <html>
            <body>
                <h1>Remote Jobs</h1>
                <p>No remote jobs matching criteria.</p>
            </body>
        </html>
        """

    # Normal response returning list of remote jobs
    return """
    <html>
        <body>
            <h1>Remote Jobs</h1>
            <div class="job-item">
                <h2 class="job-title">Remote Fullstack Dev</h2>
                <div class="job-company">Remote Co</div>
                <a class="job-link" href="http://127.0.0.1:5001/remote/job/rem1">Apply Here</a>
            </div>
            <div class="job-item">
                <h2 class="job-title">Remote DevOps Engineer</h2>
                <div class="job-company">DevOps Inc</div>
                <a class="job-link" href="http://127.0.0.1:5001/remote/job/rem2">Apply Here</a>
            </div>
        </body>
    </html>
    """

@app.route('/remote/job/<id>', methods=['GET'])
def get_remote_job(id):
    if id == "rem1":
        return """
        <html>
            <body>
                <h1>Remote Fullstack Dev</h1>
                <p>Apply by emailing careers@remote.com</p>
            </body>
        </html>
        """
    elif id == "rem2":
        return """
        <html>
            <body>
                <h1>Remote DevOps Engineer</h1>
                <p>Submit applications to devops@inc.com</p>
            </body>
        </html>
        """
    else:
        return "Job Not Found", 404

@app.route('/mock/captcha', methods=['GET'])
def mock_captcha_page():
    """
    Simulates a page blocked by a CAPTCHA / human-verification challenge.
    The detector should flag this page via the CSS selector strategy
    (.g-recaptcha) and the body-text strategy.
    """
    return """
    <html>
        <head><title>Security Check</title></head>
        <body>
            <h1>Human Verification Required</h1>
            <p>Please verify you are a human to continue.</p>
            <!-- Simulated reCAPTCHA widget (detector looks for .g-recaptcha) -->
            <div class="g-recaptcha" data-sitekey="6LeIxAcTAAAAAJcZVRqyHh71UMIEGNQ_MXjiZKhI"></div>
        </body>
    </html>
    """


@app.route('/mock/captcha-cleared', methods=['GET'])
def mock_captcha_cleared_page():
    """
    Simulates the same page AFTER the user has solved the CAPTCHA.
    No challenge widgets — the detector should return detected=False.
    """
    return """
    <html>
        <head><title>Welcome</title></head>
        <body>
            <h1>Access Granted</h1>
            <p>You have successfully verified. Continue to the site.</p>
        </body>
    </html>
    """


@app.route('/mock/cloudflare', methods=['GET'])
def mock_cloudflare_page():
    """
    Simulates a Cloudflare Browser Integrity Check interstitial.
    Detected via page title and #challenge-form selector.
    """
    return """
    <html>
        <head><title>Just a moment...</title></head>
        <body>
            <h1>Checking your browser before accessing the site.</h1>
            <form id="challenge-form" action="">
                <input type="hidden" name="cf_id" value="abc123">
            </form>
        </body>
    </html>
    """


@app.route('/mock/arkose', methods=['GET'])
def mock_arkose_page():
    """
    Simulates an Arkose Labs / FunCAPTCHA challenge (used by LinkedIn).
    Detected via iframe src and #captcha-challenge selector.
    """
    return """
    <html>
        <head><title>Verify your identity</title></head>
        <body>
            <h1>Security Verification</h1>
            <div id="captcha-challenge">
                <iframe src="https://client-api.arkoselabs.com/fc/api/?muid=dummy"></iframe>
            </div>
        </body>
    </html>
    """


@app.route('/mock/cleared', methods=['GET'])
def mock_cleared_page():
    """
    Clean 'post-solve' page accessible from a URL that does NOT contain
    any CAPTCHA trigger fragments. Used by tests to verify the negative case.
    """
    return """
    <html>
        <head><title>Welcome</title></head>
        <body>
            <h1>Access Granted</h1>
            <p>You have successfully verified. Continue to the site.</p>
        </body>
    </html>
    """


@app.route('/shutdown', methods=['POST'])
def shutdown():
    import threading
    import time
    def stop():
        time.sleep(0.1)
        os._exit(0)
    threading.Thread(target=stop).start()
    return 'Server shutting down...'

if __name__ == '__main__':
    # Flask by default prints log output to stderr.
    app.run(host='127.0.0.1', port=5001, debug=False)

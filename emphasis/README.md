# Emphasis Interior prototype
    pip install -r requirements.txt
    export ADMIN_KEY="choose-a-long-random-key"      # Windows PowerShell: $env:ADMIN_KEY="..."
    uvicorn main:app --reload
Site: http://127.0.0.1:8000  Admin: http://127.0.0.1:8000/admin
Optional email alerts: set SMTP_USER, SMTP_PASS (Gmail app password), OWNER_EMAIL.

Before going live:
- Replace sample projects, gradients (with real photos), services and budget ranges.
- Add a Privacy Policy page and the firm's contact details.
- Hosting must have a persistent disk, or leads.db is lost on redeploy.
- Phone numbers are not OTP verified.

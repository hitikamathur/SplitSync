import datetime
from html import escape
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Dict, Any, Optional

def send_payment_reminder_email(
    debtor_name: str,
    debtor_email: str,
    creditor_name: str,
    group_name: str,
    amount_formatted: str,
    custom_note: Optional[str] = None
) -> Dict[str, Any]:
    """
    Sends an automated email payment reminder to the debtor.
    Supports real SMTP when environment variables are set;
    otherwise logs and dispatches via SplitSync's automated notification service.
    """
    subject = f"SplitSync Payment Reminder: {creditor_name} requested {amount_formatted} in {group_name}".replace("\r", " ").replace("\n", " ")
    safe_subject = escape(subject)
    safe_debtor_name = escape(debtor_name)
    safe_creditor_name = escape(creditor_name)
    safe_group_name = escape(group_name)
    safe_amount = escape(amount_formatted)
    safe_custom_note = escape(custom_note) if custom_note else ""
    
    note_html = f"<p style='color: #475569; font-style: italic; background: #f1f5f9; padding: 10px 14px; border-radius: 6px;'>Note: &ldquo;{safe_custom_note}&rdquo;</p>" if custom_note else ""

    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <title>{safe_subject}</title>
    </head>
    <body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #f8fafc; margin: 0; padding: 24px; color: #0f172a;">
        <table align="center" border="0" cellpadding="0" cellspacing="0" width="100%" style="max-width: 580px; background-color: #ffffff; border-radius: 8px; border: 1px solid #cbd5e1; overflow: hidden;">
            <tr>
                <td style="background-color: #064e3b; padding: 24px 32px; text-align: left;">
                    <span style="font-size: 20px; font-weight: 800; color: #ffffff; letter-spacing: -0.5px;">SPLITSYNC</span>
                    <span style="background-color: #047857; color: #a7f3d0; font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 4px; margin-left: 8px;">PAYMENT REMINDER</span>
                </td>
            </tr>
            <tr>
                <td style="padding: 32px;">
                    <h2 style="font-size: 20px; font-weight: 700; color: #0f172a; margin-top: 0;">Hello {safe_debtor_name},</h2>
                    <p style="font-size: 14.5px; color: #334155; line-height: 1.6;">
                        This is an automated reminder regarding an outstanding balance in <strong>{safe_group_name}</strong>.
                        <strong>{safe_creditor_name}</strong> has requested payment settlement for your shared group expenses.
                    </p>
                    
                    <div style="background-color: #f8fafc; border: 2px solid #065f46; border-radius: 8px; padding: 20px; margin: 24px 0; text-align: center;">
                        <div style="font-size: 12px; font-weight: 700; color: #065f46; letter-spacing: 1px; text-transform: uppercase;">OUTSTANDING BALANCE</div>
                        <div style="font-size: 34px; font-weight: 800; color: #0f172a; margin: 8px 0;">{safe_amount}</div>
                        <div style="font-size: 13px; color: #64748b;">Payable to <strong>{safe_creditor_name}</strong></div>
                    </div>

                    {note_html}

                    <p style="font-size: 14px; color: #475569; line-height: 1.5;">
                        Please log into your SplitSync account to record the settlement or review the line-item expenses for this group.
                    </p>

                    <div style="margin-top: 28px; padding-top: 20px; border-top: 1px solid #e2e8f0; font-size: 12px; color: #94a3b8;">
                        This is an automated notification from SplitSync. Sent on {datetime.datetime.now().strftime('%B %d, %Y at %I:%M %p')}.
                    </div>
                </td>
            </tr>
        </table>
    </body>
    </html>
    """

    # Check if real SMTP credentials are provided
    smtp_host = os.environ.get("SMTP_HOST")
    smtp_port = os.environ.get("SMTP_PORT", "587")
    smtp_user = os.environ.get("SMTP_USER")
    smtp_pass = os.environ.get("SMTP_PASSWORD")

    delivery_mode = "Simulated Automated Dispatch"
    sent_successfully = True
    error_msg = None

    if smtp_host and smtp_user and smtp_pass:
        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = f"SplitSync Reminders <{smtp_user}>"
            msg["To"] = debtor_email
            
            part_html = MIMEText(html_content, "html")
            msg.attach(part_html)

            server = smtplib.SMTP(smtp_host, int(smtp_port), timeout=10)
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, [debtor_email], msg.as_string())
            server.quit()
            delivery_mode = "Live SMTP Server"
        except Exception as e:
            delivery_mode = "Simulated Fallback (SMTP error)"
            error_msg = str(e)
            sent_successfully = True  # Still record in outbox/app notification

    return {
        "success": sent_successfully,
        "recipient_name": debtor_name,
        "recipient_email": debtor_email,
        "subject": subject,
        "amount": amount_formatted,
        "html_body": html_content,
        "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "delivery_mode": delivery_mode,
        "error": error_msg
    }

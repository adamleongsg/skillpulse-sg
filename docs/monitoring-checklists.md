\# SkillPulse SG Monitoring Checklist



Group 5 capstone monitoring checks for Azure deployment.

Prepared by Hanita.



\## Regular checks

Azure Monitor alerts watch automatically. Use this checklist weekly, or when an alert comes. No daily manual ticking required.

\- \[ ] Website loads and login page opens

\- \[ ] Azure VM is running, CPU and memory normal

\- \[ ] PostgreSQL database is available, connections normal

\- \[ ] Docker containers are healthy, no restart loop

\- \[ ] Key Vault access works, no secret errors in logs



\## Weekly checks

\- \[ ] Azure Monitor alerts reviewed, no unresolved critical alerts

\- \[ ] Application logs checked for repeated errors

\- \[ ] Disk space on VM below 80 percent

\- \[ ] Backup and restore point confirmed

\- \[ ] Cost Management checked against student credit



\## If website is down

1\. Check Azure Service Health for region outage.

2\. Check VM power state and Docker container status.

3\. Check PostgreSQL availability and connection errors.

4\. Check recent GitHub Actions deployment result.

5\. Record incident time, cause and fix for group report.




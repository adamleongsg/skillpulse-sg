# SkillPulse SG — Application Improvements from V1 to V3

SkillPulse SG Version 3 introduces significant improvements in user authentication, access control, user experience and application functionality to better align with the Generation Singapore Cloud Support & DevOps Capstone Project requirements.

## 1. User Registration & Authentication

### Version 1
- Used a hardcoded Singpass login simulation rather than a genuine, secure Singpass authentication integration.
- Did not provide a complete user registration and authentication system.

### Version 3 Improvements
- Removed the simulated Singpass login.
- Implemented a proper user registration and login system.
- Introduced secure password hashing and session management.
- Implemented administrator approval for Employer and Training Provider accounts.

**Reason for improvement:** The hardcoded Singpass login did not adequately fulfil the Capstone Project’s user registration and login requirements. The new authentication system provides a more secure and practical approach to user account management. Genuine Singpass authentication may be considered as a future enhancement, subject to integration and eligibility requirements.

## 2. Role-Based Access Control (RBAC)

### Version 3 Improvements
- Implemented four distinct user roles: Candidate (Job Seeker), Employer, Vendor (Training Provider) and Administrator.
- Each role has its own dedicated workspace, navigation menu and authorised functions.
- Implemented backend authorisation checks to prevent unauthorised access to other roles’ functions and protected data.
- Restricted access to business records based on user permissions and ownership.

**Reason for improvement:** To fulfil the Capstone Project’s Role-Based Access Control requirements, improve application security and ensure that users can only access interfaces, functions and information relevant to their assigned roles.

## 3. User Interface & User Experience (UI/UX)

### Version 3 Improvements
- Introduced dedicated dashboards for all four user roles.
- Improved sidebar navigation and workspace layouts.
- Standardised colours, typography, buttons and interface components.
- Introduced Light Mode and Dark Mode.
- Improved responsive layouts for desktop and mobile devices.
- Introduced Markdown editing and preview functionality.
- Improved search, filtering, sorting and date selection.

**Reason for improvement:** To provide a more professional, consistent and user-friendly application that is easier to navigate and operate across different devices.

## 4. Recruitment & Talent Matching

### Version 3 Improvements
- Enhanced skills-based job matching and skills gap analysis.
- Improved resume upload and automated skills extraction.
- Enabled employers to publish, edit, close and reopen job vacancies.
- Enhanced applicant profile viewing and application status management.
- Introduced an opt-in Talent Pool with anonymous candidate discovery.
- Implemented reverse skills matching for employers.
- Enabled employers to invite suitable candidates to apply for jobs.
- Enabled candidates to accept or decline recruitment invitations.

**Reason for improvement:** To establish a more complete, two-way recruitment process where candidates can discover suitable jobs and employers can proactively identify potential candidates while respecting user privacy.

## 5. Training & Course Management

### Version 3 Improvements
- Enabled training providers to publish, edit, close and reopen training courses.
- Enhanced course descriptions and training information.
- Introduced structured course intake dates and date-based sorting.
- Improved learner booking and training capacity management.
- Enabled training providers to view authorised learner profiles.
- Enhanced training recommendations based on candidates’ skills gaps.

**Reason for improvement:** To provide a more practical training management system that connects skills development with employment opportunities and allows training providers to manage their courses effectively.

## 6. Corporate Training RFQ & Quotation Management

### Version 3 Improvements
- Enhanced Request for Quotation (RFQ) functionality.
- Introduced detailed RFQ descriptions with Markdown formatting.
- Enabled employers to review supplier quotations and training provider profiles.
- Enabled training providers to view employer profiles and corporate training requirements.
- Improved communication between employers and training providers through the RFQ workflow.

**Reason for improvement:** To strengthen business-to-business collaboration and provide a structured process for corporate training procurement.

## 7. Account & Profile Management

### Version 3 Improvements
- Introduced self-service account information management.
- Enabled users to update their email addresses and passwords.
- Enhanced personal, company and training provider profiles.
- Added Markdown-supported About Me sections.
- Introduced profile privacy and Talent Pool sharing preferences.
- Enabled authorised profile viewing between relevant user roles.

**Reason for improvement:** To provide users with greater control over their accounts, professional profiles and personal information while supporting recruitment and business collaboration.

## 8. Administration & Audit Logging

### Version 3 Improvements
- Introduced a dedicated Administrator Workspace.
- Centralised user account management and business account approval.
- Enabled user account activation and disablement.
- Introduced user search, profile viewing and account editing.
- Implemented audit logging with hash-chain integrity verification.
- Improved platform activity monitoring.

**Reason for improvement:** To provide effective platform administration, improve accountability and ensure that important user and administrative activities are traceable.

## Summary of Key Improvements

| Improvement Area | Version 3 Enhancement |
| --- | --- |
| Authentication | Proper user registration and login replacing simulated Singpass |
| Access Control | Dedicated role-based workspaces and backend authorisation |
| UI/UX | Modern, consistent and responsive interfaces |
| Recruitment | Enhanced job matching, Talent Pool and recruitment invitations |
| Training | Enhanced course management and learner bookings |
| Business Collaboration | Improved corporate training RFQ and quotation workflow |
| Account Management | Self-service profiles and privacy controls |
| Administration | Centralised user management and audit logging |

## Conclusion

SkillPulse SG Version 3 improves upon the initial application by providing a more secure, functional, user-friendly and role-based platform.

The improvements address the Capstone Project’s application requirements while delivering more comprehensive recruitment, skills development, training management and business collaboration workflows for all four user roles.

Scope and verification: Version 3 includes enhancements delivered through v3.2. The authentication and RBAC comparisons are based on the team’s description of Version 1. Other sections describe Version 3 enhancements without assuming every feature was absent from Version 1. Infrastructure and DevOps implementation are outside the scope of this document.

[Back to README](../README.md)

# 6CS007
# Project and Professionalism
# Proposal

## TrustGate: A Trust-Checked Threat Intelligence Sharing System Using STIX and TAXII

Student ID: 2506550
Name: Apekshya Pandeya
Group: L6CG4
Supervisor: Srijan Adhikari Sirrrr
Reader: Aashutosh Dhungana
Submitted on: 02-10-2026

---

## Table of Contents
1. Introduction of the Project
2. Academic Questions
3. Aims and Objectives
   3.1. Aims
   3.2. Objectives
4. Problem Statement
5. Project as a Solution
6. Scope and Limitations
   6.1. Scope
   6.2. Limitations
7. System Design and Artifacts
   7.1. Functional Decomposition Diagram (FDD)
   7.2. Entity Relationship Diagram (ERD)
   7.3. UML Diagrams
   7.4. Explanation of Subsystems
8. Initial Research (Literature Review)
   8.1. Standards and Guidance
   8.2. Academic Surveys
   8.3. Existing Tools
   8.4. References and Bibliography
9. Chosen Software Development Methodology
   9.1. Product Backlog
   9.2. Work Breakdown Structure
   9.3. Project Timeline (Gantt Chart)
10. Testing Strategy
   10.1. Whitebox Testing
   10.2. Blackbox Testing
   10.3. Security and Attack Testing
11. Chosen Tools and Technology
12. Conclusion

---

## 1. Introduction of the Project

When one organisation is attacked, other organisations are often attacked in the same way soon after. If the first organisation can quickly share details of the attack (for example the attacker's IP address), the others can block it before it hurts them. This is called threat intelligence sharing. To make sharing easier, standard formats exist. STIX is a standard way of describing a threat, and TAXII is a standard way of sending and receiving STIX messages between systems.

I chose this project because it joins two things I find interesting: how attacks happen and how defenders can react together. While reading about it, I noticed one worrying point. If a system automatically blocks whatever it is told to block, then a wrong or fake indicator could make it block something important, such as a company's own server or a trusted service. Many tools focus on collecting and sharing indicators, but I want to focus on deciding whether an indicator can be trusted before acting on it. That idea became TrustGate.

I will build a small, complete chain from attack to defence. First, a simple login website will be attacked from Kali Linux in my own lab with repeated wrong passwords (a brute-force attack). A detector will notice the attack by counting failed logins per IP address. The detector will then create a STIX indicator and save it on a TAXII server. A consumer will download that indicator and block the IP address. TrustGate will sit before the blocking step and check the indicator against an allowlist of IP addresses that must never be blocked and give it a confidence score. Only indicators that pass are blocked.

Finally, I will test the system by sending both real attacks and deliberately fake indicators and record how well TrustGate handles them.

## 2. Academic Questions

How can a trust-checking layer (an allowlist plus a confidence score) reduce the risk that fake or harmful threat indicators are automatically blocked when security information is shared between systems using STIX and TAXII?

To answer it, I will break it into smaller parts that I can measure:
*   How many real brute-force attacks does the detector find, and how many does it miss?
*   If fake indicators are sent, how many are blocked with TrustGate switched off, compared with TrustGate switched on?
*   Does TrustGate wrongly reject any real indicators (false rejections)? If yes, how often?
*   Does the confidence score make a useful difference compared with using the allowlist alone?

## 3. Aims and Objectives

### 3.1. Aims
1.  To build a small working system that detects a brute-force login attack, describes it in a standard format (STIX), and shares it with other systems (using TAXII).
2.  To add my own tool, TrustGate, that checks every received indicator before it is allowed to block anything.
3.  To test honestly whether TrustGate stops fake indicators while still accepting real ones.

### 3.2. Objectives
1.  Objective 1: Build a simple login web application that records successful and failed logins in a log file.
2.  Objective 2: Build a detector that counts failed logins per IP address and raises an alert when a limit is passed.
3.  Objective 3: Turn each alert into a valid STIX indicator and store it on a basic TAXII server.
4.  Objective 4: Build a consumer that downloads indicators from the TAXII server and blocks the IP address, with a simple dashboard to see indicators and blocks.
5.  Objective 5: Build TrustGate with an allowlist and a confidence score, and run a fake-indicator test against it.
6.  Objective 6: Test the whole system using Kali Linux in a safe lab and record the detection, blocking, and false-positive results.

## 4. Problem Statement

Systems that share threat information often trust what they receive. If a shared list says an IP address is bad, a connected firewall may block it automatically. This is fast, but it creates a risk. A mistake, a copy of old data, or a deliberately fake indicator can lead to blocking a legitimate address, which stops real users from reaching a service. This is a kind of attack by poisoning the shared data.

Large platforms such as MISP and OpenCTI are good at collecting, storing and sharing threat data, but they are big and complex for a student or a small organisation to set up. Simple blocking tools such as Fail2ban and CrowdSec react to attacks, but my project looks at a different point: checking how far a shared indicator can be trusted before it is used to block anything. There is a need for a small, easy-to-understand system that shows the full sharing chain and adds a simple trust check.

## 5. Project as a Solution

TrustGate solves this by adding a trust check between receiving an indicator and acting on it. It has four simple parts:
*   **Allowlist:** a list of IP addresses that must never be blocked (for example my own server and the lab gateway). If an indicator points at one of these, it is rejected.
*   **Confidence score:** each indicator gets a score from 0 to 100 based on simple rules, for example how many failed logins were seen, how recent it is, and whether the source is known.
*   **Threshold:** only indicators with a score above a set value are allowed to be blocked. Others are kept for review.
*   **Fake-indicator test:** a set of deliberately fake and wrong indicators used to check that TrustGate really protects the system.

The project is built in three levels so there is always something working to submit: Level 1 (minimum) is login app, detector, STIX and TAXII server; Level 2 (good) adds the consumer, IP blocking and a dashboard; Level 3 (extra) adds TrustGate and its test. I will only start a level when the one before it works.

## 6. Scope and Limitations

### 6.1. Scope
*   A simple login web application (sign up, log in, failed login recording).
*   A detector for brute-force login attacks using failed-login counts per IP address.
*   Creation of valid STIX indicators from detections.
*   A basic TAXII server that stores and serves those indicators.
*   A consumer that downloads indicators and blocks IP addresses (on my own lab machines).
*   A simple dashboard listing indicators and blocks.
*   TrustGate: allowlist, confidence score, and a fake-indicator test.
*   Testing in a private virtual lab using Kali Linux.

### 6.2. Limitations
To finish on time, the project will only handle one type of attack, brute-force logins. It will not cover other attacks such as malware, phishing, or denial of service. The TAXII server will be basic and will not cover every feature of the full standard. The system will run in a lab and will not be tested on a real company network or with real outside organisations. The confidence score will use simple rules and not machine learning. Because the lab is small, the results show how the idea behaves in a small test and should not be taken as proof for large real networks. If time runs short, I will stop at the last working level instead of leaving many half-finished parts.

## 7. System Design and Artifacts

### 7.1. Functional Decomposition Diagram (FDD)

```mermaid
graph TD
    A[TrustGate System] --> B[Level 1: Core System]
    A --> C[Level 2: Consumer]
    A --> D[Level 3: TrustGate]

    B --> B1(Login Web App)
    B --> B2(Detector)
    B --> B3(STIX Creator)
    B --> B4(TAXII Server)

    C --> C1(Consumer Download)
    C --> C2(Dashboard)

    D --> D1(Allowlist Check)
    D --> D2(Confidence Score)
    D --> D3(Fake-indicator Test)
```

### 7.2. Entity Relationship Diagram (ERD)

```mermaid
erDiagram
    USERS ||--o{ LOGIN_EVENTS : "generates"
    USERS {
        int id PK
        string username
        string password_hash
        datetime created_at
    }
    LOGIN_EVENTS {
        int id PK
        string username
        string source_ip
        boolean success
        datetime time
    }
    INDICATORS ||--o{ BLOCKS : "triggers"
    INDICATORS {
        int id PK
        string stix_id
        string ip_address
        int confidence
        string source
        datetime created
    }
    ALLOWLIST {
        int id PK
        string ip_address
        string reason
    }
    BLOCKS {
        int id PK
        string ip_address
        int indicator_id FK
        string decision
        string reason
        datetime time
    }
```

### 7.3. UML Diagrams

#### 7.3.1. Use Case Diagram

```mermaid
flowchart LR
    Admin([Administrator])
    Consumer([Consumer System])
    Attacker([Attacker / Kali])

    subgraph TrustGate System
        UC1(Sign up & Log in)
        UC2(Detect Brute-force)
        UC3(Create STIX Indicator)
        UC4(Store/Serve via TAXII)
        UC5(Download Indicators)
        UC6(Apply Trust Checks)
        UC7(Block IP)
        UC8(View Dashboard)
    end

    Attacker --> UC1
    Admin --> UC8
    Admin --> UC1
    Consumer --> UC5
    Consumer --> UC6
    Consumer --> UC7
    
    UC2 -.->|Includes| UC3
    UC3 -.->|Includes| UC4
```

#### 7.3.2. Activity Diagram

```mermaid
flowchart TD
    Start([Start]) --> Login[Attacker attempts login]
    Login --> Log[Log created]
    Log --> Detector{Detector checks limit}
    Detector -- Above Limit --> STIX[Create STIX Indicator]
    Detector -- Below Limit --> End([End])
    STIX --> TAXII[TAXII Server Stores]
    TAXII --> Consumer[Consumer Downloads]
    Consumer --> TrustGate{TrustGate Check}
    TrustGate -- Allowlist Match --> Reject[Reject & Log Reason]
    TrustGate -- Score < Threshold --> Hold[Hold for Review]
    TrustGate -- Pass --> Block[Block IP]
    Reject --> Dash[Update Dashboard]
    Hold --> Dash
    Block --> Dash
    Dash --> End2([End])
```

#### 7.3.3. Sequence Diagram

```mermaid
sequenceDiagram
    participant Attacker
    participant LoginApp
    participant Detector
    participant TAXII
    participant Consumer
    participant TrustGate

    Attacker->>LoginApp: Failed Logins
    LoginApp-->>Detector: Writes to log file
    Detector->>Detector: Counts failures per IP
    Detector->>TAXII: Sends STIX Indicator
    TAXII-->>Consumer: Pulls new indicators
    Consumer->>TrustGate: Validate Indicator
    TrustGate-->>Consumer: Decision (Pass/Reject/Hold)
    Consumer->>Consumer: Block IP (if Pass)
```

### 7.4. Explanation of Subsystems

*   **Login Web App:** A small website where a user can sign up and log in. Passwords will be stored as hashes, not plain text. Every login attempt, success or failure, is written to a log with the time and IP address.
*   **Detector:** A script that reads the log and counts failed logins per IP address in a time window. When the count passes the limit, it raises an alert.
*   **STIX Creator:** Takes an alert and builds a STIX indicator that says "this IP address is suspected of brute-force attacks", with the time it was seen.
*   **TAXII Server:** A basic server that stores STIX indicators in a collection and lets other systems download them over HTTP.
*   **Consumer and Dashboard:** The consumer regularly downloads new indicators and applies a block for the IP address. The dashboard is a simple web page that lists the indicators received and the blocks that were made.
*   **TrustGate:** Checks each indicator before the consumer acts on it. It first checks the allowlist, calculates a confidence score, and then decides: block, hold for review, or reject.

## 8. Initial Research (Literature Review)

### 8.1. Standards and Guidance
OASIS (2021) publishes the STIX 2.1 and TAXII 2.1 specifications. STIX describes threat information as objects such as indicators, and TAXII describes how to exchange them using collections and HTTP. These are the main technical references for my project.
Johnson et al. (2016), in the NIST Special Publication 800-150, is a guide to sharing cyber threat information. It explains why sharing helps, what can go wrong, and why organisations need to think about trust.
MITRE (no date) describes brute force as a known attack technique (T1110) in the ATT&CK knowledge base.

### 8.2. Academic Surveys
Wagner et al. (2019) review cyber threat intelligence sharing and list open research problems. I expect it to help me show that trust in shared data is a real research issue.
Tounsi and Rais (2018) survey technical threat intelligence and compare how threat data is collected and shared.

### 8.3. Existing Tools
MISP (no date) and OpenCTI (no date) are platforms for collecting and storing threat information. Both are far bigger than my project and aim at full intelligence management. Fail2ban (no date) and CrowdSec (no date) are tools that react to repeated failed logins by blocking addresses.

### 8.4. References and Bibliography
*   CrowdSec (no date) CrowdSec documentation.
*   Fail2ban (no date) Fail2ban.
*   Johnson, C., Badger, L., Waltermire, D., Snyder, J. and Skorupka, C. (2016) Guide to Cyber Threat Information Sharing.
*   MISP Project (no date) MISP Open Source Threat Intelligence Platform.
*   MITRE (no date) Brute Force: Technique T1110.
*   OASIS (2021) STIX Version 2.1 and TAXII Version 2.1.
*   OpenCTI (no date) OpenCTI documentation.

## 9. Chosen Software Development Methodology

I will use an Agile approach with Scrum ideas, working in two-week sprints. I chose this over Waterfall because I do not know every detail at the start.

### 9.1. Product Backlog

| Role | User story | Level | Priority |
| :--- | :--- | :--- | :--- |
| Admin | As an admin, I want users to sign up and log in... | Level 1 | Must |
| Admin | As an admin, I want failed logins recorded with IP... | Level 1 | Must |
| Detector | As the system, I want to count failed logins per IP... | Level 1 | Must |
| Detector | As the system, I want to create a STIX indicator... | Level 1 | Must |
| Admin | As an admin, I want a TAXII server to store and serve...| Level 1 | Must |
| Consumer | As a consumer, I want to download new indicators... | Level 2 | Should |
| Consumer | As a consumer, I want to block the IP in an indicator...| Level 2 | Should |
| Admin | As an admin, I want a dashboard of indicators and blocks...| Level 2 | Should |
| Admin | As an admin, I want an allowlist so that important... | Level 3 | Could |
| Admin | As an admin, I want each indicator to get a confidence score...| Level 3 | Could |
| Tester | As a tester, I want a fake-indicator test so I can prove...| Level 3 | Could |

### 9.2. Work Breakdown Structure

```mermaid
mindmap
  root((TrustGate Project))
    Foundation
      Setup Python & Git
      Setup Virtual Lab
    Requirements & Design
      Diagrams FDD ERD
      Backlog & WBS
      Test Plan
    Development MVP
      Login App
      Detector
      STIX Creator & TAXII
    Development Level 2
      Consumer & Blocking
      Dashboard
    Development Level 3
      Allowlist & Confidence
      Fake-indicator Test
    Testing & Delivery
      Kali Attack Tests
      Final Report
```

### 9.3. Project Timeline (Gantt Chart)

```mermaid
gantt
    title TrustGate Project Timeline (FYP Cohort 11 Calendar)
    dateFormat  YYYY-MM-DD
    axisFormat  %b %d
    
    section Planning
    Title Research & Selection       :a1, 2026-08-03, 2026-08-23
    Title Submission Window          :a2, 2026-08-24, 2026-08-31
    Supervisor Allocation            :a3, 2026-09-01, 2026-09-03
    
    section Proposal & Defense
    Write Project Proposal           :b1, 2026-09-04, 2026-10-02
    Proposal Submission              :milestone, m1, 2026-10-02, 1d
    Proposal Defense                 :b2, 2026-10-04, 2026-10-07
    
    section Holidays
    Dashain Holiday                  :crit, h1, 2026-10-12, 2026-11-09
    
    section Development
    Level 1 Core Development         :c1, 2026-11-10, 2026-12-15
    Level 2 Consumer & Dashboard     :c2, 2026-12-16, 2027-01-20
    Level 3 TrustGate & Testing      :c3, 2027-01-21, 2027-02-28
    
    section Documentation
    Literature Review                :d1, 2026-11-10, 2026-12-25
    Artefact Design & Test Plan      :d2, 2027-01-01, 2027-01-29
    Draft Report                     :d3, 2027-03-01, 2027-04-09
    
    section Final Delivery
    System Testing & Bug Fixing      :e1, 2027-04-12, 2027-04-23
    Internal Defense                 :e2, 2027-04-24, 2027-05-02
    Final Report Submission          :milestone, m2, 2027-05-24, 1d
    Viva & Poster Presentation       :e3, 2027-05-28, 2027-06-06
```

## 10. Testing Strategy

### 10.1. Whitebox Testing
This means testing the code from the inside. Examples: checking that the function that counts failed logins gives the right number for a sample log; checking that the STIX indicator created is valid; checking that the confidence score function gives the expected score for sample input; and checking that an allowlisted IP is always rejected.

### 10.2. Blackbox Testing
This means testing from the outside without looking at the code. Examples: logging in with a wrong password to check the error message; asking the TAXII server for indicators and checking they are returned; and checking that the dashboard shows the right list.

### 10.3. Security and Attack Testing
Since this is a security project, I will also run tests that match the academic question. I will run brute-force attempts from Kali Linux against my own login app in the lab and record if they are detected. I will then run a set of fake indicators (for example, pointing at the allowlisted server, at the gateway, and at an address with a low score) with TrustGate off and on, and compare what gets blocked. I will also test normal users who make a few typing mistakes to check that they are not wrongly flagged (false positives).

## 11. Chosen Tools and Technology
*   **Python:** One language for every part of the project; easy to read; has libraries for web servers and STIX.
*   **Flask (web framework):** Small and simple, good for the login app, TAXII server and dashboard.
*   **Python STIX library (stix2):** Creates valid STIX objects, so I do not write the format by hand.
*   **SQLite:** Simple database in one file, with no extra server to install.
*   **VirtualBox (or VMware):** Lets me run Kali Linux and the target app in a safe, private lab.
*   **Kali Linux:** Standard security testing system, used to run the brute-force test attacks in my own lab only.
*   **Visual Studio Code:** Free editor that works well with Python.
*   **Git and GitHub:** Saves every change and keeps a backup of the code online.
*   **Jira or Trello:** Shows the backlog and sprint tasks on a simple board.

## 12. Conclusion
In conclusion, TrustGate is a small, realistic project that looks at a real risk in threat intelligence sharing: acting automatically on shared indicators that may be wrong or fake. It builds a simple chain from a detected brute-force attack to a STIX indicator, a TAXII server and a blocking consumer, and then adds my own trust check using an allowlist and a confidence score. The project is split into three levels, so something useful can always be submitted, and each part is small enough to be built in short sprints. The testing, which includes real attacks and fake indicators in a safe lab, will give honest evidence to answer the academic question, whatever the result is. I believe this is a project I can finish on time and learn a lot from.

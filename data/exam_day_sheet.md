This is for the morning of the exam. It is for revising, not for taking in: notes are not allowed in the exam, so read it, say it back from memory, then put it away. It covers SY0-701 and the pairs of ideas that learners most often confuse.

### 1. The morning, hour by hour

Written for about three hours before you need to leave. Shorten the middle blocks if you have less. The aim is recall and a calm head, not new knowledge.

1. **First, the basics.** Eat something proper, drink water, get ready, and put what you need by the door: the booking confirmation, the identification it asks for, and anything it says you must bring. Work out the arrival time from the confirmation and leave early.
2. **30 minutes: section 2, from memory.** Cover the right-hand column. Say the difference out loud for each pair, then check. Any you miss, read twice.
3. **30 minutes: a short, targeted drill.** Open Weak areas and do 10 questions on your two lowest objectives, then one contrast drill on a pair from section 2 that you tend to confuse. Then Quick recall for 10 questions. Stop when the time is up. Do not start a full mock this morning: a bad score now helps nobody, and a full mock takes 90 minutes.
4. **20 minutes: two PBQs.** One firewall and one ordering task. Say the method aloud as you go: rules run top-down, specific above general, implicit deny at the end; and write the standard sequence in your head before you look at the items.
5. **10 minutes: the keywords and the clock** (section 4). Then stop.
6. **The last 60 to 90 minutes: no studying.** Eat again if you need to, travel, arrive early, sit quietly. If a worry comes up, write it in one line and leave it.

> **Watch out:** do not try to learn a new topic, re-read a whole lesson, or go back over a question you got wrong last week. If a fact is unfamiliar this morning, skip it. One missed topic costs far less than a panicked morning.

### 2. Common mix-ups, and how to tell them apart

Read the left column, say the difference, then check the right.

| Mix-up | How to tell |
|---|---|
| Hashing, tokenisation, masking, encryption | **Hash:** one-way, no key, same input gives the same output, proves nothing changed. **Tokenisation:** a stand-in value; the real one lives in a vault, so it is reversible only through the vault. **Masking:** hides characters (like ****1234), cannot be rebuilt from the output. **Encryption:** reversible with a key. |
| SAML, OAuth, OIDC, LDAP | **SAML:** signed XML assertions for web single sign-on. **OAuth 2.0:** delegated authorisation to use something, not proof of who you are. **OIDC:** adds sign-in (authentication) on top of OAuth. **LDAP:** queries a directory. Clue: "let this app call my account" is OAuth; "log in once to many sites" is SAML. |
| Hashing vs public-key algorithms, Diffie-Hellman, key escrow | A hash has no key and cannot be reversed. RSA and ECC use a key pair (encryption, signatures). **Diffie-Hellman** agrees a shared secret over an open line; the ephemeral form gives **forward secrecy**, so recorded traffic stays safe if a key leaks later. **Key escrow** keeps a copy of a key for recovery, and does not protect past traffic. |
| Implicit deny vs logging | **Implicit deny** is the unwritten last rule: anything not allowed is blocked. **Logging** only records. If the question says "block everything not explicitly permitted", it is implicit deny. |
| FIM, NAC posture, DLP, UBA | **FIM:** alerts when critical files change. **NAC:** decides whether a device may connect, from identity and health (posture). **DLP:** detects and stops sensitive data leaving. **UBA:** spots odd behaviour by accounts that already have access. |
| Geolocation, geographic restrictions, data sovereignty | **Sovereignty:** which country's laws apply to the data. **Geolocation:** working out where something is. **Geographic restrictions:** controls that allow or block by location. |
| Managerial vs operational (vs technical vs physical) | **Managerial:** decides and documents (policies, risk assessments, planning). **Operational:** people carrying it out day to day (training, review, guards). **Technical:** done by technology (firewall, encryption). **Physical:** locks, fences, cameras. |
| Containers vs virtual machines | **Container:** shares the host's kernel; light, weaker isolation, a kernel flaw reaches all of them. **VM:** own full operating system on a hypervisor; stronger isolation, with its own risk (VM escape). |
| Vendor due diligence, monitoring, right to audit | **Due diligence:** checking a vendor before you sign. **Monitoring:** watching them after. **Right to audit:** a contract clause that lets you inspect; it is not the same as an independent assessment, where an outside party tests. |
| Acquisition, preservation, legal hold, chain of custody | **Legal hold:** stop deleting relevant data. **Acquisition:** collecting the evidence in a sound way (write blocker, forensic image). **Preservation:** keeping it unchanged and secure afterwards. **Chain of custody:** the record of who held it and when. |
| Buffer overflow, SQL injection, XSS, CSRF, SSRF, memory injection | **Buffer overflow:** input bigger than the space, overwrites memory. **SQLi:** SQL runs on the database (fix: parameterised queries). **XSS:** script runs in other users' browsers (fix: output encoding). **CSRF:** forges a request using the victim's logged-in session. **SSRF:** makes the server send a request. **Memory injection:** code pushed into another running process. |
| Policy, standard, procedure, guideline, playbook | **Policy:** mandatory intent, high level. **Standard:** specific, measurable, mandatory requirements. **Procedure:** step by step. **Guideline:** optional advice. **Playbook:** the steps for one kind of incident. |
| CRL, OCSP, OCSP stapling | **CRL:** a list clients download from time to time. **OCSP:** the client asks in real time whether a certificate is revoked. **Stapling:** the server fetches the OCSP answer and attaches it. |
| CA, CSR, public key, private key, trust anchor | **CA:** signs and issues certificates. **CSR:** request sent to the CA, with your public key and identity. **Private key:** never leaves you. **Trust anchor:** the root a device already trusts. A "not trusted" error is a missing anchor; a "revoked" error is a revoked certificate. |
| Asset inventory vs enumeration | **Inventory:** the record of what you believe you own. **Enumeration:** actively discovering what is really there. |
| Password age, history, expiration | **History:** stops reuse of old passwords. **Age:** minimum or maximum life. **Expiration:** forces a change. Current NIST guidance favours **length**, passphrases, checking against breached lists, and no forced periodic change unless there is evidence of compromise. |
| RPO, RTO, MTTR, MTBF | **RPO:** how much data you can lose (a point in time). **RTO:** how long until the service is back. **MTTR:** average time to recover or repair. **MTBF:** average time between failures. |
| EAP-TLS vs PEAP | **EAP-TLS:** certificates on both the server and every client; strongest, heaviest. **PEAP:** certificate on the server only, with a password inside a TLS tunnel. |
| IPsec: AH, ESP, IKE | **AH:** integrity and authentication, no encryption, and it does not work through NAT because NAT changes the header it protects. **ESP:** encryption plus integrity. **IKE:** sets up the keys and the security association. |
| Symmetric vs asymmetric | **Symmetric:** one shared key, fast, for bulk data (AES). **Asymmetric:** a key pair, slower, for key exchange and signatures. |
| Continuous vs recurring | **Recurring:** repeats at set intervals. **Continuous:** runs all the time, usually automated. |
| NetFlow, packet capture, SNMP traps | **Packet capture:** full content. **NetFlow:** who talked to whom and how much, no content. **SNMP traps:** a device pushes an event or alert to a manager. |
| Data owner, custodian, controller, processor | **Owner:** accountable, decides classification and access. **Custodian:** runs and protects it day to day. **Controller:** decides why and how personal data is processed. **Processor:** processes it on the controller's behalf. |
| Zero Trust parts | **Adaptive identity:** trust is re-judged from context on each request. **Threat scope reduction:** shrink the blast radius (segment, least privilege). **Policy engine** decides, **policy administrator** opens or ends the session, **enforcement point** is the gate. An **implicit trust zone** is what Zero Trust tries to make as small as possible. |
| Technical debt vs supportability | **Technical debt:** rework owed because of past shortcuts. **Supportability:** how well it can be kept running in future. |

### 3. Quick facts to have ready

#### Cryptography and PKI in one place

| Topic | What to know |
|---|---|
| Symmetric | One shared key, fast, for bulk data. **AES** is the standard (128, 192 or 256 bit keys). 3DES is legacy and DES is broken. The weak point is sharing the key safely. |
| Asymmetric | A key pair, slower, used to share keys and to sign. **RSA** rests on the difficulty of factoring a product of two large primes. **ECC** gives the same strength with much shorter keys, so it suits phones and small devices. **Diffie-Hellman** agrees a shared secret and does not encrypt data. |
| Who uses which key | **Confidentiality:** encrypt with the recipient's public key, they decrypt with their private key. **Signature:** sign with your own private key, anyone verifies with your public key. A signature gives integrity, authentication and non-repudiation. |
| TLS in one line | Asymmetric methods at the start to authenticate and agree a session key, then a symmetric cipher for the data, because symmetric is much faster. Ephemeral Diffie-Hellman gives forward secrecy. |
| Hashing | One-way, fixed-length output, no key. SHA-256 and SHA-3 are sound; **MD5 and SHA-1 are broken** for collisions. **HMAC** adds a secret key, so it proves integrity and who sent it, but not non-repudiation (both sides hold the key). |
| Passwords | **Salt:** a unique random value per password, defeats rainbow tables and hides that two users share a password. **Key stretching** (PBKDF2, bcrypt, scrypt, Argon2): deliberately slow hashing to make guessing expensive. A plain fast hash is the wrong choice for passwords. |
| Getting a certificate | 1. Generate a key pair. 2. Send a **CSR** (your public key and identity, signed with your private key) to the CA. 3. The CA validates you. 4. The CA **signs a certificate** that binds your public key to your identity, using the CA's private key. 5. Clients check the chain up to a root they already trust. |
| Certificate types | **Self-signed:** no third party vouches for it. **Wildcard:** covers every name at one level, such as `*.example.com`. **SAN:** lists the exact names a certificate covers. A **root CA** is often kept offline and an **intermediate CA** does the day-to-day issuing. |
| Revocation | A revoked certificate can still be inside its dates. Trusting the root does not undo a revocation. **CRL:** a downloaded list. **OCSP:** ask in real time. **OCSP stapling:** the web server attaches a recent signed answer, so visitors do not depend on the responder being up. |
| Where keys live | **TPM:** a chip on the device that holds keys and checks boot integrity. **HSM:** a hardened dedicated device for generating, storing and using keys, as for a CA. **Key management system:** manages the life cycle of many keys. **Secure enclave:** an isolated area inside the processor. **Key escrow:** a recovery copy of a key held by a trusted party. |
| Hiding data | **Steganography:** hides that a message exists. **Tokenisation:** a vault holds the real value. **Masking:** hides part of the value for good. **Levels of encryption:** full-disk, volume, partition, file, database, record. |

#### Incident response, in order

Preparation, detection, analysis, **containment**, eradication, recovery, lessons learned. Contain before you clean up. Lessons learned is last.

#### Disaster recovery sites

| Site | What it is |
|---|---|
| Hot | Ready now, data kept current. Fastest and dearest. |
| Warm | Equipment there, data must be restored. Hours to days. |
| Cold | Space and power only. Days to weeks, cheapest. |
| Mobile | A self-contained unit driven to where it is needed. |
| Geographic dispersion | Spread over distant regions so one event cannot take everything. |

#### Backups

**Full:** everything. **Incremental:** changes since the last backup of any kind; quick to take, restore needs the full plus every increment. **Differential:** changes since the last full; restore needs the full plus the latest differential. **Snapshot:** a point-in-time image. **Replication:** a live copy elsewhere.

#### Risk

**SLE** = asset value x exposure factor. **ALE** = SLE x ARO (how often a year). A control is worth it when it cuts ALE by more than it costs a year. Responses: avoid, mitigate, transfer (insurance moves the cost, not the risk), accept.

#### Controls

**Categories:** technical, managerial, operational, physical. **Types:** preventive, deterrent, detective, corrective, compensating (a substitute when the real control cannot be used), directive.

#### Vulnerability scores (CVSS)

Low 0.1 to 3.9, Medium 4.0 to 6.9, High 7.0 to 8.9, Critical 9.0 to 10.0. Exploited now and reachable from the internet beats a higher score on something nobody can reach. Credentialed scans see more and give fewer false positives.

#### Penetration tests

**Environment:** known (full information), partially known, unknown. **Teams:** offensive (red), defensive (blue), integrated (shared, sometimes called purple).

#### Email authentication

**SPF:** which servers may send for the domain. **DKIM:** a signature on the message. **DMARC:** what receivers should do when those fail, plus reports.

#### Firewalls and IDS

Rules run top-down; specific above general; implicit deny at the end. **IDS** detects and alerts; **IPS** sits inline and blocks. A **screened subnet** holds public-facing servers. **Fail-open** lets traffic through when the device fails; **fail-closed** blocks it.

#### Third parties

SLA (service levels), MOA and MOU (agreement or intent between parties), MSA (master terms), SOW and work order (the specific job), NDA (confidentiality), BPA (partners sharing profit and loss).

#### Audits and assurance

**Internal:** compliance, audit committee, self-assessment. **External:** regulatory, independent third-party audit, assessment. An **attestation** is a formal statement of how controls are designed and operate.

#### Commonly asked ports

| Port | Service |
|---|---|
| 20 and 21 | FTP |
| 22 | SSH, SFTP |
| 23 | Telnet |
| 25, 587, 465 | SMTP, submission, SMTPS |
| 49 | TACACS+ (TCP) |
| 53 | DNS |
| 67 and 68 | DHCP |
| 69 | TFTP |
| 80, 443 | HTTP, HTTPS |
| 88 | Kerberos |
| 110, 995 | POP3, POP3S |
| 123 | NTP |
| 143, 993 | IMAP, IMAPS |
| 161, 162 | SNMP, SNMP traps |
| 389, 636 | LDAP, LDAPS |
| 445 | SMB |
| 514 | Syslog (UDP) |
| 1812, 1813 | RADIUS authentication, accounting |
| 3389 | RDP |

### 4. In the exam

- **The facts:** up to 90 questions in 90 minutes, a mix of multiple choice and performance-based questions. The result is scaled from 100 to 900, and 750 passes. It is not a percentage, so you cannot count how many you may miss. Check CompTIA's current candidate page and your booking for anything that has changed.
- **The clock:** about a minute per multiple-choice question, with a reserve for the PBQs. Look at the time at the halfway point. Never leave a question blank.
- **PBQs:** if one looks long, flag it, do the multiple-choice questions, and come back with the time left. Know how the review screen works before you rely on this. Partial credit is possible, so fill in what you can.
- **If you are given a whiteboard or notepad,** the first thing to write is what you most fear forgetting: the IR order, SLE and ALE, RPO against RTO, and the AH, ESP and IKE line.
- **Read the last sentence first,** then the scenario for the constraints (legacy, cannot patch, must not disrupt, needs evidence). They usually remove two options.
- **Acronyms are bare in the exam.** Recognise what each one does, not the spelling.

| Word in capitals | What to do |
|---|---|
| BEST | Several may work. Pick the one that fits the scenario most closely, and the root cause over the symptom. |
| FIRST, NEXT | It is about order. Containment comes before eradication; you cannot rebuild what you have not contained. |
| NOT, LEAST, EXCEPT | Find the odd one out. Reread the answer you chose against the question. |

> **Exam tip:** say each pair in section 2 aloud once more, then put the sheet away. You have done the work, and the last hour is for arriving calm.

This is revision, not a prediction of your result. A practice percentage is not a scaled score, and nothing here guarantees a pass.

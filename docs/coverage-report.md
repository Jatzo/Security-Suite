# Objective coverage report

Produced by running `python scripts/validate_content.py --write-report`. Do not edit by hand.

Status: **covered** means at least one lesson teaches the topic and at least two practice questions test it.
Guide coverage is the teacher's assessment of the supplied study guide (see `data/guide/sections.json`).

| Topic | Name | Lessons | Questions | Guide coverage | Guide pages | Status |
|---|---|---|---|---|---|---|
| 1.1.categories | Control categories | L1.1 | 26 | partial | 3, 4, 5 | covered |
| 1.1.types | Control types | L1.1 | 41 | partial | 3, 4, 5, 49, 50, 51, 52 | covered |
| 1.2.cia | Confidentiality, Integrity, and Availability (CIA) | L1.2a | 9 | full | 5, 6 | covered |
| 1.2.non-repudiation | Non-repudiation | L1.2a | 9 | full | 5, 6 | covered |
| 1.2.aaa | Authentication, Authorization, and Accounting (AAA) | L1.2a | 16 | partial | 6, 7 | covered |
| 1.2.gap-analysis | Gap analysis | L1.2a | 6 | partial | 7, 8 | covered |
| 1.2.zero-trust | Zero Trust | L1.2a | 20 | partial | 7, 8 | covered |
| 1.2.physical | Physical security | L1.2b | 17 | partial | 8 | covered |
| 1.2.deception | Deception and disruption technology | L1.2b | 9 | partial | 9, 33, 34 | covered |
| 1.3.business-processes | Business processes impacting security operation | L1.3 | 31 | partial | 9, 10 | covered |
| 1.3.technical-implications | Technical implications | L1.3 | 20 | none | none | covered |
| 1.3.documentation | Documentation and version control | L1.3 | 11 | partial | 9, 10 | covered |
| 1.4.pki | Public key infrastructure (PKI) | L1.4a, L1.4b | 18 | partial | 10, 11 | covered |
| 1.4.encryption | Encryption | L1.4a | 33 | partial | 10, 11 | covered |
| 1.4.tools | Cryptographic tools | L1.4a | 10 | none | none | covered |
| 1.4.obfuscation | Obfuscation | L1.4a | 14 | partial | 25, 26 | covered |
| 1.4.hashing | Hashing, salting and key stretching | L1.4b | 18 | partial | 10, 11 | covered |
| 1.4.signatures | Digital signatures | L1.4b | 10 | partial | 10, 11 | covered |
| 1.4.blockchain | Blockchain and open public ledger | L1.4b | 7 | partial | 10, 11 | covered |
| 1.4.certificates | Certificates | L1.4b | 31 | partial | 10, 11 | covered |
| 2.1.actors | Threat actors | L2.1 | 41 | partial | 13, 14 | covered |
| 2.1.attributes | Attributes of actors | L2.1 | 29 | partial | 13, 14 | covered |
| 2.1.motivations | Motivations | L2.1 | 34 | partial | 13, 14 | covered |
| 2.2.message-file-voice | Message, image, file and voice vectors | L2.2a | 25 | partial | 14, 15 | covered |
| 2.2.removable | Removable devices | L2.2a | 7 | partial | 14, 15 | covered |
| 2.2.software | Vulnerable, unsupported and agent-based software | L2.2a | 11 | none | none | covered |
| 2.2.networks | Unsecure networks | L2.2a | 8 | partial | 14, 15 | covered |
| 2.2.ports-credentials | Open service ports and default credentials | L2.2a | 12 | none | none | covered |
| 2.2.supply-chain | Supply chain vectors | L2.2a | 11 | partial | 14, 15 | covered |
| 2.2.social-engineering | Human vectors and social engineering | L2.2b | 26 | partial | 14, 15 | covered |
| 2.3.application | Application vulnerabilities | L2.3a | 21 | partial | 15, 16 | covered |
| 2.3.os-web | OS-based and web-based vulnerabilities | L2.3a | 18 | partial | 15, 16 | covered |
| 2.3.hardware | Hardware vulnerabilities | L2.3a | 15 | partial | 15, 16 | covered |
| 2.3.virtualisation-cloud | Virtualization and cloud-specific vulnerabilities | L2.3b | 13 | partial | 15, 16 | covered |
| 2.3.supply-chain | Supply chain vulnerabilities | L2.3b | 14 | none | none | covered |
| 2.3.crypto-misconfig | Cryptographic vulnerabilities and misconfiguration | L2.3b | 14 | partial | 15, 16 | covered |
| 2.3.mobile | Mobile device vulnerabilities | L2.3b | 10 | none | none | covered |
| 2.3.zero-day | Zero-day | L2.3b | 8 | partial | 15, 16 | covered |
| 2.4.malware | Malware attacks | L2.4a | 16 | partial | 16, 17, 18 | covered |
| 2.4.physical | Physical attacks | L2.4a | 7 | none | none | covered |
| 2.4.network | Network attacks | L2.4b | 17 | partial | 16, 17, 18 | covered |
| 2.4.application | Application attacks | L2.4c | 22 | none | none | covered |
| 2.4.crypto | Cryptographic attacks | L2.4d | 8 | none | none | covered |
| 2.4.password | Password attacks | L2.4d | 10 | partial | 16, 17, 18 | covered |
| 2.4.indicators | Indicators | L2.4d | 21 | partial | 16, 17, 18 | covered |
| 2.5.segmentation-isolation | Segmentation and isolation | L2.5 | 14 | partial | 18, 19 | covered |
| 2.5.access-control | Access control, allow lists and least privilege | L2.5 | 15 | partial | 18, 19 | covered |
| 2.5.patching-config | Patching, configuration enforcement and decommissioning | L2.5 | 15 | partial | 18, 19 | covered |
| 2.5.encryption-monitoring | Encryption and monitoring as mitigations | L2.5 | 13 | partial | 18, 19 | covered |
| 2.5.hardening | Hardening techniques | L2.5 | 19 | partial | 30, 31 | covered |
| 3.1.cloud | Cloud architecture and the responsibility matrix | L3.1a | 29 | partial | 21, 22, 23 | covered |
| 3.1.iac-serverless-microservices | Infrastructure as code, serverless and microservices | L3.1a | 22 | partial | 21, 22, 23 | covered |
| 3.1.network-infrastructure | Network infrastructure models | L3.1b | 16 | none | none | covered |
| 3.1.onprem-centralisation | On-premises and centralized vs. decentralized | L3.1a | 14 | partial | 21, 22, 23 | covered |
| 3.1.virtualisation-containers | Virtualization and containerization | L3.1a | 16 | partial | 21, 22, 23 | covered |
| 3.1.specialised-systems | IoT, ICS/SCADA, RTOS and embedded systems | L3.1b | 21 | partial | 21, 22, 23 | covered |
| 3.1.high-availability | High availability as an architecture concept | L3.1b | 9 | none | none | covered |
| 3.1.considerations | Architecture considerations | L3.1b | 24 | none | none | covered |
| 3.2.placement-zones | Device placement, security zones, attack surface and connectivity | L3.2a | 28 | partial | 23, 24, 25 | covered |
| 3.2.failure-modes-attributes | Failure modes and device attributes | L3.2a | 22 | none | none | covered |
| 3.2.appliances | Network appliances | L3.2a | 30 | partial | 23, 24, 25 | covered |
| 3.2.port-security | Port security | L3.2a | 21 | partial | 23, 24, 25 | covered |
| 3.2.firewalls | Firewall types | L3.2b | 24 | partial | 23, 24, 25 | covered |
| 3.2.secure-communication | Secure communication and access | L3.2b | 30 | partial | 23, 24, 25 | covered |
| 3.2.control-selection | Selection of effective controls | L3.2b | 17 | none | none | covered |
| 3.3.data-types | Data types | L3.3 | 20 | none | none | covered |
| 3.3.classifications | Data classifications | L3.3 | 19 | partial | 25, 26 | covered |
| 3.3.considerations | General data considerations | L3.3 | 24 | partial | 25, 26 | covered |
| 3.3.methods | Methods to secure data | L3.3 | 40 | partial | 25, 26 | covered |
| 3.4.high-availability | High availability: load balancing vs. clustering | L3.4a | 9 | partial | 27, 28 | covered |
| 3.4.sites | Site considerations | L3.4a | 17 | partial | 27, 28 | covered |
| 3.4.diversity | Platform diversity and multi-cloud systems | L3.4a | 8 | none | none | covered |
| 3.4.continuity-capacity | Continuity of operations and capacity planning | L3.4a | 9 | partial | 27, 28 | covered |
| 3.4.testing | Resilience testing | L3.4b | 9 | partial | 27, 28 | covered |
| 3.4.backups | Backups | L3.4b | 21 | partial | 27, 28 | covered |
| 3.4.power | Power | L3.4a | 7 | partial | 27, 28 | covered |
| 4.1.baselines | Secure baselines | L4.1a | 8 | partial | 30, 31 | covered |
| 4.1.hardening-targets | Hardening targets | L4.1a | 19 | partial | 30, 31 | covered |
| 4.1.wireless | Wireless installation and security settings | L4.1b | 17 | partial | 23, 24, 25 | covered |
| 4.1.mobile | Mobile solutions | L4.1b | 11 | partial | 30, 31 | covered |
| 4.1.appsec | Application security, sandboxing and monitoring | L4.1c | 18 | none | none | covered |
| 4.2.acquisition-assignment | Acquisition and assignment/accounting | L4.2 | 24 | partial | 31, 32 | covered |
| 4.2.tracking | Monitoring and asset tracking | L4.2 | 18 | partial | 31, 32 | covered |
| 4.2.disposal | Disposal and decommissioning | L4.2 | 23 | partial | 31, 32 | covered |
| 4.3.identification | Vulnerability identification methods | L4.3a | 28 | partial | 32, 33 | covered |
| 4.3.analysis | Vulnerability analysis and prioritisation | L4.3b | 25 | none | none | covered |
| 4.3.response | Vulnerability response and remediation | L4.3b | 17 | partial | 32, 33 | covered |
| 4.3.validation-reporting | Validation of remediation and reporting | L4.3b | 7 | partial | 32, 33 | covered |
| 4.4.activities | Monitoring computing resources and monitoring activities | L4.4 | 28 | partial | 33, 34 | covered |
| 4.4.tools | Monitoring tools | L4.4 | 35 | partial | 33, 34 | covered |
| 4.5.firewall | Firewall rules, access lists and screened subnets | L4.5a | 23 | none | none | covered |
| 4.5.ids-ips | IDS/IPS trends and signatures | L4.5a | 14 | partial | 33, 34 | covered |
| 4.5.web-dns-filtering | Web filtering and DNS filtering | L4.5a | 15 | none | none | covered |
| 4.5.os-security-protocols | Operating system security and secure protocols | L4.5b | 17 | partial | 23, 24, 25, 53 | covered |
| 4.5.email-security | Email security | L4.5b | 20 | none | none | covered |
| 4.5.endpoint-data | FIM, DLP, NAC, EDR/XDR and user behaviour analytics | L4.5b | 20 | partial | 23, 24, 25, 33, 34 | covered |
| 4.6.lifecycle | Provisioning, permissions and identity proofing | L4.6a | 13 | none | none | covered |
| 4.6.federation-sso | Federation, SSO, interoperability and attestation | L4.6a | 22 | partial | 34, 35, 36 | covered |
| 4.6.access-controls | Access control models | L4.6a | 19 | partial | 34, 35, 36, 49, 50, 51, 52 | covered |
| 4.6.mfa | Multifactor authentication | L4.6b | 20 | partial | 6, 7, 34, 35, 36 | covered |
| 4.6.passwords | Password concepts | L4.6b | 18 | partial | 34, 35, 36 | covered |
| 4.6.pam | Privileged access management tools | L4.6b | 12 | partial | 34, 35, 36 | covered |
| 4.7.use-cases | Use cases of automation and scripting | L4.7 | 39 | partial | 36 | covered |
| 4.7.benefits-considerations | Benefits and other considerations | L4.7 | 19 | partial | 36 | covered |
| 4.8.process | Incident response process | L4.8a | 19 | partial | 37 | covered |
| 4.8.training-testing | Incident response training and testing | L4.8a | 11 | none | none | covered |
| 4.8.rca-hunting | Root cause analysis and threat hunting | L4.8a | 10 | none | none | covered |
| 4.8.forensics | Digital forensics | L4.8b | 29 | partial | 37, 38 | covered |
| 4.9.log-data | Log data | L4.9 | 47 | partial | 37, 38 | covered |
| 4.9.data-sources | Other data sources | L4.9 | 29 | none | none | covered |
| 5.1.documents | Guidelines, policies, standards and procedures | L5.1a | 25 | partial | 40, 41, 42 | covered |
| 5.1.external | External considerations | L5.1b | 11 | partial | 40, 41, 42 | covered |
| 5.1.structures | Monitoring, revision and governance structures | L5.1b | 15 | none | none | covered |
| 5.1.roles | Roles and responsibilities for systems and data | L5.1b | 14 | partial | 25, 26, 40, 41, 42 | covered |
| 5.2.identification-assessment | Risk identification and assessment types | L5.2a | 6 | none | none | covered |
| 5.2.analysis | Risk analysis | L5.2a | 18 | partial | 42, 43 | covered |
| 5.2.register-appetite | Risk register, tolerance and appetite | L5.2b | 17 | partial | 42, 43 | covered |
| 5.2.strategies | Risk management strategies and reporting | L5.2b | 15 | partial | 42, 43 | covered |
| 5.2.bia | Business impact analysis | L5.2b | 11 | partial | 49, 50, 51, 52 | covered |
| 5.3.assessment | Vendor assessment | L5.3 | 21 | partial | 43, 44 | covered |
| 5.3.selection | Vendor selection | L5.3 | 11 | partial | 43, 44 | covered |
| 5.3.agreements | Agreement types | L5.3 | 18 | partial | 43, 44 | covered |
| 5.3.monitoring | Vendor monitoring, questionnaires and rules of engagement | L5.3 | 17 | partial | 43, 44 | covered |
| 5.4.reporting | Compliance reporting | L5.4a | 7 | partial | 44, 45 | covered |
| 5.4.consequences | Consequences of non-compliance | L5.4a | 14 | partial | 44, 45 | covered |
| 5.4.monitoring | Compliance monitoring | L5.4a | 17 | none | none | covered |
| 5.4.privacy | Privacy | L5.4b | 23 | none | none | covered |
| 5.5.attestation-internal | Attestation and internal audits | L5.5a | 27 | partial | 45, 46 | covered |
| 5.5.external | External audits and assessments | L5.5a | 20 | partial | 45, 46 | covered |
| 5.5.pentest | Penetration testing | L5.5b | 43 | partial | 45, 46 | covered |
| 5.6.phishing | Phishing awareness | L5.6a | 13 | partial | 46, 47 | covered |
| 5.6.anomalous-behaviour | Anomalous behaviour recognition | L5.6a | 13 | none | none | covered |
| 5.6.training | User guidance and training | L5.6b | 22 | partial | 46, 47 | covered |
| 5.6.programme | Reporting, monitoring, development and execution | L5.6b | 12 | partial | 46, 47 | covered |

## Topics not covered by the supplied guide (30)

These are taught from the official objectives and supplementary sources listed in each lesson.

- 1.3.technical-implications: Technical implications
- 1.4.tools: Cryptographic tools
- 2.2.software: Vulnerable, unsupported and agent-based software
- 2.2.ports-credentials: Open service ports and default credentials
- 2.3.supply-chain: Supply chain vulnerabilities
- 2.3.mobile: Mobile device vulnerabilities
- 2.4.physical: Physical attacks
- 2.4.application: Application attacks
- 2.4.crypto: Cryptographic attacks
- 3.1.network-infrastructure: Network infrastructure models
- 3.1.high-availability: High availability as an architecture concept
- 3.1.considerations: Architecture considerations
- 3.2.failure-modes-attributes: Failure modes and device attributes
- 3.2.control-selection: Selection of effective controls
- 3.3.data-types: Data types
- 3.4.diversity: Platform diversity and multi-cloud systems
- 4.1.appsec: Application security, sandboxing and monitoring
- 4.3.analysis: Vulnerability analysis and prioritisation
- 4.5.firewall: Firewall rules, access lists and screened subnets
- 4.5.web-dns-filtering: Web filtering and DNS filtering
- 4.5.email-security: Email security
- 4.6.lifecycle: Provisioning, permissions and identity proofing
- 4.8.training-testing: Incident response training and testing
- 4.8.rca-hunting: Root cause analysis and threat hunting
- 4.9.data-sources: Other data sources
- 5.1.structures: Monitoring, revision and governance structures
- 5.2.identification-assessment: Risk identification and assessment types
- 5.4.monitoring: Compliance monitoring
- 5.4.privacy: Privacy
- 5.6.anomalous-behaviour: Anomalous behaviour recognition

## Remaining content gaps (0)

None.

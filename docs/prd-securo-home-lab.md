# PRD — Securo Home Lab

Status: Draft  
Version: 1.0  
Project: Personal Finance Infrastructure  
Application: [Securo](https://usesecuro.com?utm_source=chatgpt.com)

## 1. Overview

Deploy and maintain a self-hosted instance of Securo for personal financial management, with automated bank synchronization, reliable backups, and a low-maintenance infrastructure.

Initially, Securo will run locally on a MacBook. Once a dedicated home lab server is available, the application and its existing data will be migrated to UmbrelOS.

## 2. Objectives

- Maintain full ownership and control over financial data.
- Automate financial transaction imports from Nubank.
- Simplify application deployment and version upgrades.
- Ensure data persistence, integrity, and recoverability.
- Minimize infrastructure costs and manual maintenance.

## 3. Functional requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-01 | Run Securo locally on macOS using Docker | P0 |
| FR-02 | Deploy Securo on a dedicated UmbrelOS server | P0 |
| FR-03 | Migrate existing data without data loss | P0 |
| FR-04 | Easily upgrade Securo to newer versions | P0 |
| FR-05 | Automatically synchronize Nubank transactions | P0 |
| FR-06 | Prevent duplicate transactions during synchronization | P0 |
| FR-07 | Perform automated daily backups to AWS S3 | P0 |
| FR-08 | Restore the application from an S3 backup | P0 |
| FR-09 | Securely access Securo from other devices | P1 |
| FR-10 | Receive notifications for backup and synchronization failures | P1 |

## 4. Proposed architecture

Initial host: MacBook · Final host: Home lab with UmbrelOS

## 5. Technical requirements

| Component | Technology |
| --- | --- |
| Initial environment | macOS + Docker Desktop |
| Production environment | UmbrelOS |
| Application | Securo |
| Deployment | Docker / Docker Compose |
| Bank integration | Pluggy, Nubank MCP or alternative |
| Backup storage | AWS S3 |
| Backup scheduling | Cron or equivalent |
| Remote access | Tailscale (proposed) |
| Configuration management | Git repository |
| Secrets management | Environment variables outside Git |

## 6. Implementation roadmap

1. **Phase 1 — Local environment**
   - Deploy Securo on the MacBook.
   - Configure persistent storage.
   - Import historical financial data.
   - Document installation and configuration.
2. **Phase 2 — Bank integration**
   - Evaluate Pluggy, Nubank MCP and alternatives.
   - Automate bank account and credit card synchronization.
   - Implement duplicate prevention and error handling.
3. **Phase 3 — Backup and recovery**
   - Configure an encrypted, private S3 bucket.
   - Automate daily database and application data backups.
   - Configure backup retention.
   - Validate the restoration process.
4. **Phase 4 — Home lab migration**
   - Install UmbrelOS on the dedicated server.
   - Deploy Securo.
   - Restore existing data from the MacBook.
   - Configure secure remote access.
   - Validate all integrations.
5. **Phase 5 — Maintenance and upgrades**
   - Implement a repeatable version upgrade process.
   - Create backups before upgrades.
   - Support rollback in case of failure.
   - Monitor application health.

## 7. Non-functional requirements

| Requirement | Target |
| --- | --- |
| Bank synchronization | At least daily |
| Backup frequency | Every 24 hours |
| Backup retention | 30 days |
| Maximum acceptable data loss (RPO) | 24 hours |
| Recovery time (RTO) | Under 1 hour |
| Availability | 24/7 after home lab migration |
| Security | Encrypted backups and private network access |
| Maintenance | Minimal manual intervention |

## 8. Success criteria

### Project completion

0/7

- Securo runs continuously on UmbrelOS.
- All historical financial data is preserved during migration.
- Nubank transactions are imported automatically without duplicates.
- Daily backups are successfully uploaded to S3.
- The application can be restored from a backup.
- Application upgrades require minimal manual intervention.
- Financial data is not publicly exposed.

## 9. Open decisions

- Bank integration: Pluggy vs. Nubank MCP vs. another provider, considering cost, reliability, and compatibility with Securo.
- Deployment: Native UmbrelOS application vs. custom Docker deployment.
- Upgrades: Manual version upgrades vs. automated release detection.
- Backups: Database dumps and persistent storage backup strategy.
- Hardware: Dedicated home lab server selection.

The proposed backup retention, recovery targets, and Tailscale usage are initial defaults. Securo's compatibility with each integration and deployment method still needs technical validation.

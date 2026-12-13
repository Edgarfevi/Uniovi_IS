# Project Plan

**Status**: Planning
**Created**: 2026-12-04
**Mode**: NEW

---

## 1. Project Overview

**Goal**: Build a multipage Streamlit analytics application with SQLite persistence and an AI chatbot. Keep data access, analytics, and chat integrations independently testable. The available requirements do not identify the real data source, KPI definitions, CSV schema, AI provider/model, or whether chat history should persist; the defaults below are proposals for review, not confirmed domain decisions.

**App Type**: Full-stack SSR

**API Login**: No

**Mode**: NEW

**Deployment Plan**: No deployment plan found

---

## 2. Streamlit — Full-stack Web Application

| Component | Technology |
|-----------|-----------|
| **Language** | Python |
| **Runtime** | CPython |
| **Framework** | Streamlit |
| **Package Manager** | pip |
| **Test Runner** | pytest |
| **Mocking Library** | unittest.mock |
| **Test Command** | `python -m pytest` |
| **Orchestration** | docker-compose |

Streamlit owns both the server-rendered UI and application execution in one Python service; no separate JavaScript frontend or REST API is proposed. Use a provider adapter for the chatbot. Treat the AI integration as an enhancement so analytics remain usable when no model provider is configured. Proposed data intake is CSV, with parsed records persisted in SQLite; confirm the data source and schema before implementation. Chat history remains session-only unless persistence is explicitly requested.

---

## 3. Services Required

| Azure Service | Role in App | Environment Variable | Default Value (Local) | Classification |
|---------------|------------|---------------------|----------------------|----------------|
| SQLite (local, not Azure-managed) | Persist imported analytics records and saved analysis snapshots | `DATABASE_PATH` | `data/analytics.db` | Essential |
| AI model provider (TBD; no Azure resource selected) | Generate chatbot responses from the active analytics context | `AI_PROVIDER`, `AI_MODEL`, `AI_API_KEY` | Unset; assistant reports that it is not configured | Enhancement |

No Azure resource or model deployment has been selected in the submitted requirements. Keep provider-specific credentials out of source control and configure them outside the application. SQLite is the requested persistence layer; do not silently replace it with an Azure database.

---

## 4. Prerequisites

### Run

| Tool | Service(s) | Installed | Version |
|------|------------|-----------|---------|
| Python | Streamlit App | ✅ | CPython 3.13.11 (`/home/edgar/miniconda3/bin/python3`) |
| pip | Streamlit App | ✅ | 25.3 (Python 3.13) |
| pytest | Streamlit App | ❓ | Not confirmed |

### Debug

| Tool | Service(s) | Installed | Version |
|------|------------|-----------|---------|
| Chrome | Streamlit App | ❓ | Not detected; Linux fallback |
| `ms-python.python` | Streamlit App | ✅ | Extension folder detected |
| `ms-python.debugpy` | Streamlit App | ✅ | Extension folder detected |

No container emulator is required for the currently selected local SQLite store. Double-check that all tools marked ❓ are installed before proceeding. The detected Python interpreter and pip are available; confirm the dependency set supports Python 3.13 when creating the project environment.

---

## 5. Design System & UI

**Component Library**: Streamlit native components + Pico.css
**Style Direction**: A calm, data-dense analytics workspace with clear metric hierarchy, quiet teal accents, warm amber highlights, and restrained elevation. Prioritize readable tables and chart labels over decorative content.
**Typography**: system-ui, -apple-system, "Segoe UI", sans-serif

### Color Palette

| Token | Hex | Usage |
|-------|-----|-------|
| `primary` | `#0F766E` | Active analytics navigation, primary actions, and selected filters |
| `accent` | `#D97706` | Trend highlights and attention states in analytics |
| `surface` | `#F5F8F8` | Workspace canvas |
| `text` | `#172B3A` | Metric values, table content, and page titles |
| `muted` | `#607581` | Period labels, helper text, and secondary metadata |
| `border` | `#D9E3E5` | Filter, table, and panel boundaries |

### Pages

| Page | Route | Purpose | Layout |
|------|-------|---------|--------|
| Dashboard | `/` | Summarize dataset volume, quality, and recent activity trends | `header, sidebar, main, grid, table` |
| Data Explorer | `/data-explorer` | Filter and inspect records from an imported CSV dataset | `header, sidebar, form, table, empty` |
| AI Assistant | `/ai-assistant` | Ask questions about the active dataset and review grounded responses | `header, sidebar, main, tabs, form, error` |

The CSV intake and generic activity metrics are reviewable assumptions because no data sources, formats, fields, or KPI definitions were supplied. Replace the illustrative sample values with domain-approved examples before implementation.

### Sample Content

All values below are illustrative preview data, not facts about a supplied dataset.

Dashboard — analytics snapshot:
| Metric | Current | Change |
|--------|---------|--------|
| Rows analyzed | 24,860 | +8.2% |
| Records passing validation | 99.4% | +0.6 pp |
| Active datasets | 3 | +1 |

Monthly activity:
| Period | Events | Change |
|--------|--------|--------|
| Nov 2026 | 24,860 | +8.2% |
| Oct 2026 | 22,980 | +5.1% |
| Sep 2026 | 21,340 | +3.7% |

Data Explorer — sample activity records:
| Record | Category | Date | Value | Status |
|--------|----------|------|-------|--------|
| EVT-4821 | Product use | 2026-11-28 | 184 | Valid |
| EVT-4822 | Search | 2026-11-28 | 96 | Review |
| EVT-4823 | Export | 2026-11-27 | 43 | Valid |

AI Assistant — example question: “What changed this month?” Example answer: “The illustrative activity sample shows 24,860 events in November, up 8.2% from October.” The assistant must distinguish sample/demo data from a loaded dataset.

---

## 6. Project Structure

```text
analytics_app/
├── app.py
├── pages/
│   ├── 1_Data_Explorer.py
│   └── 2_AI_Assistant.py
├── src/
│   ├── config.py
│   ├── analytics/
│   │   ├── metrics.py
│   │   └── validation.py
│   ├── data/
│   │   ├── csv_import.py
│   │   └── sqlite_repository.py
│   ├── assistant/
│   │   ├── provider.py
│   │   └── context.py
│   └── ui/
│       └── navigation.py
├── tests/
│   ├── test_metrics.py
│   ├── test_csv_import.py
│   ├── test_sqlite_repository.py
│   └── test_assistant.py
├── data/
│   └── .gitkeep
├── .env.example
├── pyproject.toml
└── README.md
```

---

## 7. Route Definitions

These are Streamlit page routes, not REST endpoints. Streamlit handles page rendering and interactions; no standalone HTTP API is included in this plan.

| # | Method | Path | Description | Request Body | Response Body | Status Codes |
|---|--------|------|-------------|-------------|--------------|-------------|
| 1 | GET | `/` | Render dashboard metrics and activity trends | — | Streamlit dashboard page | 200 |
| 2 | GET | `/data-explorer` | Render CSV dataset filters and record table | — | Streamlit data explorer page | 200 |
| 3 | GET | `/ai-assistant` | Render dataset-aware chat interface | — | Streamlit assistant page | 200 |

---

## 8. Next Steps

1. Review the proposed CSV import path, example analytics fields/KPIs, AI provider selection, and chat-history behavior; the requirements submission did not specify these details.
2. Run **azure-project-scaffold** to execute the approved plan.
3. Run **azure-project-integrate** to wire live data, smoke-test the backend, and create any required migrations.
4. Run **azure-debug-plan** → **azure-debug-generate** for local debugging configuration.
5. Run the **azure-deploy** agent when ready; it uses **azure-app-onboard** for architecture, cost estimation, IaC generation, provisioning, and health verification.

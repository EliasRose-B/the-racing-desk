# The Racing Desk — Capstone Project Plan

**Project type:** Solo project  
**Developer:** Elias Rose  
**AI Agent:** Ami  
**Project:** The Racing Desk

## 1. PLAN

### Team & Idea
This is a solo project. I will be responsible for planning, development, testing and deployment.

The Racing Desk is a horse-racing research and analysis platform featuring Ami, a personalised AI assistant that helps users research horses, understand races, analyse odds and make informed decisions.

### Problem, User & Use Case
Horse-racing information is spread across different sources, making it difficult for enthusiasts to research races and compare horses efficiently.

The Racing Desk aims to bring racing information, research tools and AI assistance together in one platform.

**Target users:** Horse-racing enthusiasts and people interested in researching horse racing and betting markets.

**User stories:**
1. As a racing enthusiast, I want to research horses and their pedigrees so that I can better understand their racing potential.
2. As a user, I want to ask Ami questions about races and odds so that I can receive useful explanations and analysis.
3. As a returning user, I want Ami to remember my preferences so that her assistance becomes more personalised over time.

### Architecture

**Core components:**
- Flask backend to handle requests and API endpoints.
- Claude API to power Ami's conversations.
- Memory system to extract and store user preferences.
- Racing data sources to provide race, horse, pedigree and odds information.
- Frontend built with HTML, CSS and JavaScript.
- SQLite database for persistent storage.

**Architecture diagram:**

```text
       USER
         |
         v
  THE RACING DESK
     FRONTEND
         |
         v
    FLASK BACKEND
         |
    +----+-----+
    |          |
    v          v
  AMI AI    DATABASE
    |       (SQLite)
    |
    v
 CLAUDE API
    |
    v
 RACING DATA
  SOURCES
```

### Repository & Environment

**Repository:** GitHub repository to be created.

**Local setup:**
1. Clone the repository.
2. Create a Python virtual environment.
3. Install dependencies using `pip install -r requirements.txt`.
4. Configure API keys in a `.env` file.
5. Start the Flask application.

### Sprint Plan

| Sprint | Tasks | Owner |
|---|---|---|
| 1 | Project setup, Flask backend and API configuration | Developer |
| 2 | Build the desk interface and paper components | Developer |
| 3 | Integrate Ami and Claude API | Developer |
| 4 | Implement memory and personalisation | Developer |
| 5 | Integrate racing information and analysis | Developer |
| 6 | Testing, documentation and deployment | Developer |

## 2. BUILD

### Core Development
- Develop Ami's conversational logic and personality.
- Integrate the Claude API.
- Implement automatic memory extraction and storage.
- Connect relevant racing data sources.
- Build the frontend and connect it to the backend.

All development tasks will be completed by the project developer.

### Code Reviews
As this is a solo project, I will review my own code, test individual features and debug issues during development. I will use version control to track changes and maintain a stable working version.

### Check-ins
At each instructor check-in, I will demonstrate progress, including:
- Project architecture and initial backend.
- Working Racing Desk interface.
- Ami's conversational functionality.
- Memory and racing data integration.
- Completed features and testing results.

### Reliability
The application will validate incoming requests and handle API failures gracefully.

If Ami cannot reach the AI service, the application will display an appropriate error message rather than crash. Missing racing information will be clearly identified rather than invented.

## 3. POLISH & DEPLOY

### User Interface
The application will use Flask with an HTML, CSS and JavaScript frontend.

The interface will resemble a racing analyst's desk, featuring a wooden background, scattered research papers, racecards, horse profiles and notebooks.

Users will interact with these documents to explore information and access Ami through an integrated chat interface.

### Deployment
The planned deployment platform is Render. The application will be configured for deployment once local development and testing are complete.

### Documentation
The README will explain:
- Project overview and purpose.
- Main features.
- Technologies and architecture.
- Installation instructions.
- Environment variables and API configuration.
- How to run the application.
- Known limitations.

### Security
- Store API keys in environment variables.
- Exclude `.env` from version control.
- Validate and limit incoming user input.
- Apply request rate limiting.
- Avoid exposing sensitive information in error messages.

### Testing
- Test backend API endpoints.
- Test Ami's responses and conversation handling.
- Test memory extraction and retrieval.
- Test database operations.
- Test frontend interactions.
- Test error handling and invalid inputs.
- Perform an end-to-end test before deployment.

---

**Project objective:** Build a functional, personalised horse-racing research platform that combines useful racing information with an intelligent AI assistant.
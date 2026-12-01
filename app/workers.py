from __future__ import annotations

WORKERS = [
    {
        "id": "researcher",
        "name": "TyrÄjas",
        "group": "Bendrieji",
        "icon": "â",
        "description": "Informacijos paieÅ¡ka, Å¡altiniÅ³ vertinimas ir santraukos.",
    },
    {
        "id": "analyst",
        "name": "Analitikas",
        "group": "Bendrieji",
        "icon": "â«",
        "description": "DuomenÅ³ analizÄ, palyginimai ir rekomendacijos.",
    },
    {
        "id": "engineer",
        "name": "InÅ¾inierius",
        "group": "Bendrieji",
        "icon": "â",
        "description": "Techniniai sprendimai, kodas ir automatizavimas.",
    },
    {
        "id": "reviewer",
        "name": "Recenzentas",
        "group": "Bendrieji",
        "icon": "â",
        "description": "RezultatÅ³ patikra, klaidÅ³ ir spragÅ³ paieÅ¡ka.",
    },
    {
        "id": "legal_advisor",
        "name": "TeisÄs patarÄjas",
        "group": "Specializuoti",
        "icon": "Â§",
        "description": "Lietuvos teisÄ, daugiabuÄiai ir teisÄkÅ«ros iniciatyvos.",
    },
    {
        "id": "project_manager",
        "name": "ProjektÅ³ vadovas",
        "group": "Specializuoti",
        "icon": "â",
        "description": "PDB IS, charteriai, RACI, Gantt ir rizikÅ³ valdymas.",
    },
    {
        "id": "building_passport",
        "name": "Statinio pasas",
        "group": "Specializuoti",
        "icon": "â¤",
        "description": "RegistrÅ³ centro duomenys ir statiniÅ³ pasÅ³ rengimas.",
    },
    {
        "id": "remote_service",
        "name": "Nuotolinis aptarnavimas",
        "group": "Specializuoti",
        "icon": "â",
        "description": "BonoDomo DI asistento ir Cofis procesai.",
    },
    {
        "id": "portfolio_analyst",
        "name": "Portfelio analitikas",
        "group": "Specializuoti",
        "icon": "â",
        "description": "ProjektÅ³ KPI, portfelio bÅ«klÄ, dronai ir plotai.",
    },
]

WORKER_IDS = {worker["id"] for worker in WORKERS}

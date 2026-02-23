---
genome:
  id: "genome_api_service"
  name: "REST API Service Genome"
  version: "0.1.0"

development:
  stages:
    - name: "gastrulation"
      order: 1
      genes: ["project_scaffold", "config_base"]

morphogens:
  - name: "API_ENDPOINT"
    source_gene: "routes"
    initial_concentration: 1.0
    decay_rate: 0.1

regulatory_network:
  activations:
    - regulator: "project_scaffold"
      targets: ["config_base", "models", "routes"]
  inhibitions: []
---

# API Service Genome

This genome encodes a RESTful API service with the following capabilities:

## Features
- User CRUD operations
- Authentication middleware
- Database integration

## Expression Pattern
When activated, this genome should generate:
1. FastAPI application scaffold
2. SQLAlchemy models
3. API route handlers
4. Pydantic schemas

# Implementation Plan: Eliminate Duplicate CORS Headers in AWS Lambda Deployment

> **Author**: Principal Software Architect & DevSecOps Engineer  
> **Date**: 2026-11-30  
> **Target Branch**: `main`  
> **Scope**: AWS Deployment Pipeline (`.github/workflows/deploy-app.yml`) and FastAPI CORS Config (`solar-api/app/main.py`)

---

## 1. Existing Implementation Analysis

- When an HTTP request with `Origin: http://panpro-solar-web-497695248454-ap-southeast-2.s3-website-ap-southeast-2.amazonaws.com` is sent to `https://6klgqhqqbjthezdcupgf6x6dxe0vdswz.lambda-url.ap-southeast-2.on.aws`, the response contains:
  ```http
  access-control-allow-origin: http://panpro-solar-web-497695248454-ap-southeast-2.s3-website-ap-southeast-2.amazonaws.com
  access-control-allow-origin: http://panpro-solar-web-497695248454-ap-southeast-2.s3-website-ap-southeast-2.amazonaws.com
  vary: Origin
  vary: Origin
  ```
- **Source of Header 1**: FastAPI's `CORSMiddleware` in `solar-api/app/main.py`.
- **Source of Header 2**: AWS Lambda Function URL's built-in CORS handler configured in `.github/workflows/deploy-app.yml` via `--cors '{"AllowOrigins":["*"],...}'`.
- **Client Failure**: The browser console raises:
  `The 'Access-Control-Allow-Origin' header contains multiple values '..., ...', but only one is allowed.`

---

## 2. Problem Definition & Desired Outcome

- **Problem**: Duplicate CORS headers cause web browsers to block API responses (`200 OK`) as security violations.
- **Desired Outcome**:
  1. Exactly **one** `Access-Control-Allow-Origin` header must be returned on all HTTP responses and `OPTIONS` preflight checks.
  2. The S3 web client (`http://panpro-solar-web-497695248454-ap-southeast-2.s3-website-ap-southeast-2.amazonaws.com`) must successfully parse responses from `/v1/solar/quote`, `/v1/solar/autocomplete`, and `/v1/solar/mesh.glb`.

---

## 3. Dependency & File Inspection

- Affected files:
  1. `.github/workflows/deploy-app.yml` (Reset Lambda Function URL CORS to empty `{}` so Lambda does not inject duplicate headers)
  2. `solar-api/app/main.py` (Verify FastAPI CORS middleware configuration)

---

## 4. Impact Analysis

- **Backward Compatibility**: Fully backward compatible. FastAPI continues to handle CORS for all browser clients.
- **Security**: No relaxation of security boundaries. FastAPI allows all origins for public quote and autocomplete lookups while strictly validating schemas.
- **Blast Radius**: Confined to Lambda Function URL configuration and CI/CD workflow.

---

## 5. Phased Implementation Roadmap

### Phase 1: CI/CD Workflow CORS Adjustment
- Update `.github/workflows/deploy-app.yml` to set `--cors "{}"` on `aws lambda create-function-url-config` and `aws lambda update-function-url-config`.
- This strips Lambda's duplicate headers and delegates CORS handling entirely to FastAPI.

### Phase 2: Backend Application CORS Verification
- Review `solar-api/app/main.py` to ensure `CORSMiddleware` cleanly responds to both simple and preflight requests with a single, valid header set.

### Phase 3: Automated Quality & Build Gates
- Run backend pytest suite (`pytest solar-api/tests`).
- Run frontend vitest suite (`npm test -- --run`).
- Run production build (`npm run build`).

### Phase 4: Push to Main & Live Verification
- Commit as `fix(cors): delegate cors handling to fastapi to prevent duplicate lambda headers`.
- Push to `origin/main` to trigger the automated deployment.
- Verify live endpoint headers with `curl -i -H "Origin: ..."` to confirm only a single `access-control-allow-origin` header is returned.

---

## 6. Acceptance Criteria

- [ ] `curl -i -H "Origin: ..."` returns exactly **one** `access-control-allow-origin` header.
- [ ] No duplicate `vary: Origin` headers in the response.
- [ ] Web browser no longer raises `multiple values for Access-Control-Allow-Origin`.
- [ ] Autocomplete, 3D mesh GLB, and solar quote calculations render successfully on the S3 frontend.

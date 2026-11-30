# Implementation Plan: AWS Lambda Function URL & CI/CD Frontend API Resolution

> **Author**: Principal Software Architect & DevSecOps Engineer  
> **Date**: 2026-11-30  
> **Target Branch**: `main`  
> **Scope**: AWS Deployment Pipeline (`.github/workflows/deploy-app.yml`) and Frontend API Client Config (`solar-web/src/api/`)

---

## 1. Existing Implementation Analysis

- In `.github/workflows/deploy-app.yml`:
  - When Lambda function `panpro-solar-api` already exists, execution branches into the `if` block, which only executes `aws lambda update-function-code` and `aws lambda wait function-updated`.
  - The `create-function-url-config` and `add-permission` commands only exist in the `else` branch (new function creation), leaving existing functions without an active Function URL or without CORS headers.
  - Step `Retrieve Live API Endpoint` executes `aws lambda get-function-url-config`. When no Function URL exists, it fails quietly on stderr, outputting an empty string into `$GITHUB_OUTPUT`.
  - In `deploy-frontend`, `VITE_API_BASE_URL: ""` is provided during `npm run build`.
- In `solar-web/src/api/solarClient.ts` and `tariffClient.ts`:
  - `API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/+$/, '') || 'http://127.0.0.1:8000';`
  - In production on S3, this inlines `'http://127.0.0.1:8000'`.
  - Client browsers visiting `http://panpro-solar-web-497695248454-ap-southeast-2.s3-website-ap-southeast-2.amazonaws.com` attempt to call `http://127.0.0.1:8000/v1/solar/quote`, immediately failing with `TypeError: Failed to fetch`.

---

## 2. Problem Definition & Desired Outcome

- **Problem**: Remote users accessing the S3-hosted web application cannot analyze sites because the web application targets `127.0.0.1:8000` rather than the live AWS Lambda backend.
- **Desired Outcome**:
  1. The AWS Lambda backend must guarantee an active, public Function URL with comprehensive CORS (`AllowOrigins: *`, `AllowMethods: *`, `AllowHeaders: *`).
  2. The CI/CD pipeline must enforce a hard gate: if `api_url` cannot be retrieved, the pipeline aborts immediately rather than deploying a broken frontend.
  3. The frontend build must compile with the live `VITE_API_BASE_URL` pointing to `https://<url-id>.lambda-url.ap-southeast-2.on.aws`.
  4. The frontend client code must include a protective check that warns developers/users if a remote build is missing an API configuration instead of silently falling back to `127.0.0.1:8000`.

---

## 3. Dependency & File Inspection

- Affected files:
  1. `.github/workflows/deploy-app.yml` (AWS Lambda Function URL idempotency, CORS, error handling, hard gate)
  2. `solar-web/src/api/solarClient.ts` (API base URL resolution with production host detection)
  3. `solar-web/src/api/tariffClient.ts` (API base URL resolution alignment)

---

## 4. Impact Analysis

- **Backward Compatibility**: Fully backward compatible. Local development (`npm run dev`) on `localhost` continues targeting `http://127.0.0.1:8000`.
- **Infrastructure Impact**: Configures/updates CORS and public invocation permissions on AWS Lambda `panpro-solar-api` in `ap-southeast-2`.
- **Deployment Blast Radius**: Confined to GitHub Actions deployment workflow and client API URL resolution.

---

## 5. Cross-Tier Specification

### Tier 1: GitHub Actions CI/CD (`.github/workflows/deploy-app.yml`)
1. **Idempotent Function URL Configuration**:
   - Run whether function was created OR updated.
   - If Function URL does not exist: call `create-function-url-config --auth-type NONE --cors '{"AllowOrigins":["*"],"AllowMethods":["*"],"AllowHeaders":["*"],"MaxAge":86400}'`.
   - If Function URL already exists: call `update-function-url-config --auth-type NONE --cors '{"AllowOrigins":["*"],"AllowMethods":["*"],"AllowHeaders":["*"],"MaxAge":86400}'`.
2. **Idempotent Public Access Permissions**:
   - Grant `lambda:InvokeFunctionUrl` for `*` with `--function-url-auth-type NONE`.
   - Grant `lambda:InvokeFunction` for `*`.
3. **Strict Validation Gate**:
   - Test `CLEAN_URL`. If empty, fail with `exit 1`.
   - In `deploy-frontend`, assert `VITE_API_BASE_URL` is non-empty before starting `npm run build`.

### Tier 2: Frontend API Client (`solarClient.ts` and `tariffClient.ts`)
1. Determine `isLocalhost = typeof window !== 'undefined' && (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1');`
2. If `import.meta.env.VITE_API_BASE_URL` is provided: sanitize and use it.
3. If not provided and `isLocalhost`: fall back to `http://127.0.0.1:8000`.
4. If not provided and not on localhost: log a clear diagnostic and throw a descriptive configuration error.

---

## 6. Security & Performance Implications

- **CORS Defense**: Explicitly configure CORS on AWS Lambda Function URL so preflight `OPTIONS` requests succeed without being rejected by browser cross-origin security policies.
- **Secrets Management**: Secrets remain strictly within GitHub Actions repository secrets (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`).
- **Latency**: Function URL directly invokes Lambda container via AWS Lambda Web Adapter (`AWS_LWA_PORT=8000`) without API Gateway overhead.

---

## 7. Edge Cases & Failure Scenarios

1. *Function URL takes a few seconds to become active*: Handled by AWS CLI idempotency check.
2. *Browser cache of previous index.html*: Cache invalidation achieved via S3 sync `--delete` and Vite hashed asset names (`index-[hash].js`).
3. *Local dev without env vars*: Remains 100% functional on `http://127.0.0.1:8000`.

---

## 8. Phased Implementation Roadmap

### Phase 1: CI/CD Pipeline Workflow Hardening
- Refactor `deploy-app.yml` Lambda deployment step to guarantee Function URL and CORS setup.
- Add strict validation checks in `get-endpoint` and `deploy-frontend`.

### Phase 2: Frontend Client URL Resolution Safety
- Update `solar-web/src/api/solarClient.ts` and `solar-web/src/api/tariffClient.ts` to intelligently detect localhost vs remote host.

### Phase 3: Verification & Test Gates
- Run TypeScript check (`tsc --noEmit`).
- Run Vitest tests (`npm test -- --run`).
- Run Pytest tests (`pytest solar-api/tests`).
- Run Production Build (`npm run build`).

### Phase 4: Push to Main & Pipeline Monitoring
- Commit changes with conventional commit `fix(deploy): ensure lambda function url with cors and validate frontend api endpoint`.
- Push to `origin/main` to trigger AWS deployment.

---

## 9. Acceptance Criteria

- [ ] `.github/workflows/deploy-app.yml` guarantees Function URL creation with CORS on every build.
- [ ] Pipeline fails immediately if AWS does not return a valid Function URL.
- [ ] `VITE_API_BASE_URL` is successfully injected during S3 frontend compilation.
- [ ] Remote S3 website no longer attempts to query `127.0.0.1:8000`.
- [ ] Automated test suites pass 100%.

---

## 10. Testing & Validation Procedures

1. **TypeScript Verification**:
   ```powershell
   & "solar-web/node_modules/.bin/tsc.cmd" --noEmit -p solar-web/tsconfig.json
   ```
2. **Frontend Unit Tests**:
   ```powershell
   npm.cmd --prefix solar-web test -- --run
   ```
3. **Backend Unit Tests**:
   ```powershell
   & "solar-api/.venv/Scripts/python.exe" -m pytest solar-api/tests
   ```
4. **Vite Production Bundler**:
   ```powershell
   npm.cmd --prefix solar-web run build
   ```
